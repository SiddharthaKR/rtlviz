"""One-shot, hierarchy-preserving Yosys elaboration with a content cache."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import tempfile
from dataclasses import dataclass

from jinja2 import Environment, FileSystemLoader, StrictUndefined
import pyslang

from . import ANALYZER_VERSION


class FrontendError(RuntimeError):
    """An input, toolchain, or elaboration failure; previous results stay intact."""

    def __init__(self, message: str, *, frontend: str | None = None,
                 fallback_reason: str | None = None):
        super().__init__(message)
        self.frontend = frontend
        self.fallback_reason = fallback_reason


@dataclass(frozen=True)
class Elaboration:
    netlist: Path
    revision: str
    cache_hit: bool
    frontend: str
    log: Path
    requested_frontend: str
    fallback_reason: str | None = None
    warnings: tuple[str, ...] = ()
    split_results: tuple[dict, ...] = ()


def digest(value: object) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def file_hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def quote(value: str | Path) -> str:
    value = str(value)
    if any(c in value for c in '\n\r\0'):
        raise FrontendError('Newlines and NUL are not allowed in Yosys arguments')
    return '"' + value.replace('\\', '\\\\').replace('"', '\\"') + '"'


def run(command: list[str], timeout: float) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(command, capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise FrontendError(str(exc)) from exc


def source_dependencies(files: list[Path], includes: list[Path], defines: dict[str, str]) -> set[Path]:
    """Use the real SV preprocessor to discover includes, never parse RTL by regex."""
    manager = pyslang.SourceManager()
    options = pyslang.parsing.PreprocessorOptions()
    options.additionalIncludePaths = list(map(str, includes))
    options.predefines = [f'{k}={v}' for k, v in defines.items()]
    options.predefines += ['SYNTHESIS=1', 'YOSYS=1']
    tree = pyslang.syntax.SyntaxTree.fromFiles(list(map(str, files)), manager, pyslang.Bag([options]))
    # Retain the tree through enumeration because its buffers reference this manager.
    return {manager.getFullPath(b).resolve() for b in tree.sourceManager.getAllBuffers()
            if manager.getFullPath(b).is_file()}


def blackbox_interfaces(path: Path) -> tuple[list[str], str]:
    """Preserve parsed signatures/parameters, excluding vendor implementation bodies."""
    tree = pyslang.syntax.SyntaxTree.fromFile(str(path))
    members = getattr(tree.root, 'members', [tree.root])
    names, declarations = [], []
    for module in members:
        if module.kind != pyslang.syntax.SyntaxKind.ModuleDeclaration:
            continue
        names.append(module.header.name.valueText)
        body = [str(m) for m in module.members if m.kind in {
            pyslang.syntax.SyntaxKind.ParameterDeclarationStatement,
            pyslang.syntax.SyntaxKind.PortDeclaration,
        }]
        declarations.append('(* blackbox *)\n' + str(module.header) + '\n' +
                            '\n'.join(body) + '\nendmodule\n')
    return names, '\n'.join(declarations)


def _elaborate_once(
    files: list[Path], *, top: str, cache_dir: Path = Path('.rtlviz/cache'),
    include_dirs: list[Path] | None = None, params: dict[str, str] | None = None,
    defines: dict[str, str] | None = None, stubs: list[Path] | None = None,
    frontend: str, yosys: str = 'yosys', timeout: float = 60,
    xilinx: bool = False, requested_frontend: str, keep_portwidths: bool = False,
    fallback_reason: str | None = None,
) -> Elaboration:
    if not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_$]*', top):
        raise FrontendError('Top must be an ordinary Verilog module identifier')
    executable = shutil.which(yosys)
    if not executable:
        raise FrontendError(f'Yosys executable not found: {yosys}')
    files = [Path(p).resolve(strict=True) for p in files]
    if not files:
        raise FrontendError('At least one RTL file is required')
    includes = [Path(p).resolve(strict=True) for p in (include_dirs or [])]
    libraries = [Path(p).resolve(strict=True) for p in (stubs or [])]
    params, defines = params or {}, defines or {}
    for key in [*params, *defines]:
        if not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_$]*', key):
            raise FrontendError(f'Invalid parameter/define name: {key}')
    version_run = run([executable, '-V'], timeout)
    if version_run.returncode:
        raise FrontendError(version_run.stderr)
    slang = None
    if frontend == 'slang':
        slang = run([executable, '-Q', '-T', '-m', 'slang', '-p', 'help read_slang'], timeout)
        if slang.returncode:
            raise FrontendError('yosys-slang unavailable: ' + slang.stderr)
    suite = Path(executable).resolve().parent.parent
    plugin = suite / 'share/yosys/plugins/slang.so'
    if xilinx:
        for name in ['cells_sim.v', 'cells_xtra.v']:
            path = suite / 'share/yosys/xilinx' / name
            if not path.is_file():
                raise FrontendError(f'Xilinx primitive library missing: {path}')
            libraries.append(path)
    template_dir = Path(__file__).parent / 'yosys'
    template_file = template_dir / 'script.ys.j2'
    recipe = dict(files=list(map(str, files)), top=top, include_dirs=list(map(str, includes)),
                  params=params, defines=defines, libraries=list(map(str, libraries)),
                  frontend=frontend, requested_frontend=requested_frontend, keep_portwidths=keep_portwidths,
                  yosys=version_run.stdout.strip(),
                  slang=file_hash(plugin) if frontend == 'slang' and plugin.exists() else
                        (slang.stdout if slang is not None else None),
                  analyzer=ANALYZER_VERSION, script=file_hash(template_file))
    if frontend == 'slang':
        # Invalidate pre-inventory caches that omitted resolved top parameters.
        recipe['parameter_inventory'] = file_hash(Path(__file__).with_name('parameters.py'))
    warnings = ((f'elaborated with read_verilog (slang failed: {fallback_reason})',)
                if fallback_reason else ())
    # Conservative include inventory catches additions/shadowing as well as edits.
    # Yosys's dependency output adds actual includes outside these search roots.
    candidates = set(files + libraries) | source_dependencies(files, includes, defines)
    for directory in set(includes + [p.parent for p in files]):
        for suffix in ('*.vh', '*.svh'):
            candidates.update(p.resolve() for p in directory.rglob(suffix) if p.is_file())
    cache_dir = cache_dir.resolve()
    cache_dir.mkdir(parents=True, exist_ok=True)
    index = cache_dir / (digest(recipe) + '.index.json')
    if index.exists():
        try:
            saved = json.loads(index.read_text())
            deps = {Path(p) for p in saved['dependencies']}
            manifest = {str(p): file_hash(p) for p in candidates | deps}
            revision = digest([recipe, manifest])
            netlist = cache_dir / f'{revision}.json'
            if revision == saved['revision'] and netlist.exists():
                json.loads(netlist.read_text())
                return Elaboration(netlist, revision, True, frontend, cache_dir / f'{revision}.log',
                                   requested_frontend, fallback_reason, tuple(saved.get('warnings', warnings)))
        except (OSError, ValueError, KeyError):
            pass
    with tempfile.TemporaryDirectory(prefix='rtlviz-', dir=cache_dir) as temp:
        work = Path(temp)
        output, depfile = work / 'netlist.json', work / 'deps.mk'
        options = []
        parameter_libraries = []
        for directory in includes:
            options.extend(['-I', quote(directory)]) if frontend == 'slang' else options.append('-I' + quote(directory))
        for key, value in sorted(defines.items()):
            options.append('-D' + quote(f'{key}={value}'))
        if frontend == 'slang':
            for key, value in sorted(params.items()):
                options.extend(['-G', quote(f'{key}={value}')])
            for number, library in enumerate(libraries):
                names, declarations = blackbox_interfaces(library)
                interface = work / f'library-{number}.sv'
                interface.write_text(declarations)
                parameter_libraries.append(interface)
                options.extend(['-v', quote(interface)])
                for name in names:
                    options.extend(['--blackboxed-module', name])
        slang_args = work / 'slang.f'
        slang_args.write_text('--keep-hierarchy\n--allow-use-before-declare\n--top ' + top + '\n' +
                              ' '.join(options) + '\n' + '\n'.join(map(quote, files)) + '\n')
        env = Environment(loader=FileSystemLoader(template_dir), undefined=StrictUndefined,
                          keep_trailing_newline=True)
        script = env.get_template('script.ys.j2').render(
            frontend=frontend, libraries=list(map(quote, libraries)), top=top,
            options=' '.join(options), files=' '.join(map(quote, files)),
            params={k: quote(v) for k, v in params.items()}, output=quote(output),
            slang_args=str(slang_args), keep_portwidths=keep_portwidths)
        script_path = work / 'script.ys'
        script_path.write_text(script)
        before = {str(p): file_hash(p) for p in candidates}
        process = run([executable, '-Q', '-T', '-E', str(depfile), '-s', str(script_path)], timeout)
        log = process.stdout + process.stderr
        if process.returncode or not output.exists():
            failure = cache_dir / 'last-error.log'
            failure.write_text(log)
            raise FrontendError(log[-12000:])
        raw = json.loads(output.read_text())
        module_parameters = {}
        if frontend == 'slang':
            from .parameters import top_parameters
            module_parameters, parameter_warnings = top_parameters(
                files, top=top, include_dirs=includes, defines=defines,
                params=params, libraries=parameter_libraries)
            warnings += parameter_warnings
        if any(file_hash(Path(p)) != h for p, h in before.items()):
            raise FrontendError('RTL inputs changed during elaboration; retry')
        dependencies = set(candidates)
        if depfile.exists():
            body = depfile.read_text().replace('\\\n', ' ')
            for line in body.splitlines():
                if ': ' in line:
                    for name in shlex.split(line.split(': ', 1)[1]):
                        p = Path(name).resolve()
                        if p.is_file() and not p.is_relative_to(work):
                            dependencies.add(p)
        manifest = {str(p): file_hash(p) for p in sorted(dependencies)}
        revision = digest([recipe, manifest])
        netlist = cache_dir / f'{revision}.json'
        logfile = cache_dir / f'{revision}.log'
        os.replace(output, netlist)
        logfile.write_text(log)
        record = dict(revision=revision, recipe=recipe, dependencies=manifest,
                      module_parameters=module_parameters,
                      frontend=frontend, requested_frontend=requested_frontend,
                      fallback_reason=fallback_reason, warnings=warnings)
        (cache_dir / f'{revision}.metadata.json').write_text(json.dumps(record, indent=2, sort_keys=True))
        staged = work / 'index.json'
        staged.write_text(json.dumps(record, indent=2, sort_keys=True))
        os.replace(staged, index)
        return Elaboration(netlist, revision, False, frontend, logfile,
                           requested_frontend, fallback_reason, warnings)


def first_error(message: str) -> str:
    lines = message.splitlines()
    located = next((line.strip() for line in lines if re.search(r':\d+(?::\d+)?: ERROR:', line)), None)
    return located or next((line.strip() for line in lines if 'ERROR:' in line), message.strip().split('\n')[0])


def elaborate(files: list[Path], *, top: str, frontend: str = 'auto', split_modules=None, **options) -> Elaboration:
    """Use one frontend for the entire design; auto retries from a fresh process."""
    if split_modules:
        from .split import elaborate_split
        return elaborate_split(files, top=top, frontend=frontend, split_modules=split_modules, **options)
    if frontend not in {'auto', 'slang', 'verilog'}:
        raise FrontendError('frontend must be auto, slang, or verilog')
    selected = 'slang' if frontend == 'auto' else frontend
    try:
        return _elaborate_once(files, top=top, frontend=selected,
                               requested_frontend=frontend, **options)
    except FrontendError as error:
        if frontend != 'auto':
            error.frontend = selected
            raise
        reason = first_error(str(error))
    try:
        return _elaborate_once(files, top=top, frontend='verilog', requested_frontend='auto',
                               fallback_reason=reason, **options)
    except FrontendError as error:
        raise FrontendError(f'slang failed: {reason}\nread_verilog failed: {error}',
                            frontend='verilog', fallback_reason=reason) from error
