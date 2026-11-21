"""P12 lint loop helper: one bounded, located diagnostic list per call.

Runs `verilator --lint-only -Wall` (fallback `iverilog -g2012 -Wall`) on the
given sources and returns errors first, deduplicated, at most `limit` items,
each with five source lines of context. Lint findings are a successful
response; only a missing/failed tool run is an error.
"""
from pathlib import Path
import re
import shutil
import subprocess

VERILATOR = re.compile(r'^%(?P<severity>Error|Warning)(?:-(?P<code>[A-Z0-9_]+))?: '
                       r'(?P<file>[^:\s][^:]*):(?P<line>\d+):(?:(?P<column>\d+):)? (?P<message>.*)$')
IVERILOG = re.compile(r'^(?P<file>[^:\s][^:]*):(?P<line>\d+): (?:(?P<severity>error|warning|sorry): )?(?P<message>.*)$')
CONTEXT = 2  # lines on each side: five lines in total


class LintError(ValueError):
    pass


def select_tool(tool):
    order = ['verilator', 'iverilog'] if tool == 'auto' else [tool]
    for name in order:
        path = shutil.which(name)
        if path:
            return name, path
    raise LintError(f'lint: no usable linter found ({" / ".join(order)} not on PATH)')


def command(tool, executable, files, top, include_dirs, defines):
    if tool == 'verilator':
        cmd = [executable, '--lint-only', '-Wall', '--quiet-stats']
        if top:
            cmd += ['--top-module', top]
        cmd += [f'-I{p}' for p in include_dirs]
        cmd += [f'-D{k}={v}' for k, v in defines.items()]
    else:
        cmd = [executable, '-g2012', '-Wall', '-o', '/dev/null']
        if top:
            cmd += ['-s', top]
        cmd += [f'-I{p}' for p in include_dirs]
        cmd += [f'-D{k}={v}' for k, v in defines.items()]
    return cmd + [str(f) for f in files]


def parse(tool, text, cwd):
    items = []
    for raw in text.splitlines():
        if tool == 'verilator':
            match = VERILATOR.match(raw)
            if match:
                items.append(dict(severity=match['severity'].lower(), code=match['code'],
                                  file=match['file'], line=int(match['line']),
                                  column=int(match['column']) if match['column'] else None,
                                  message=match['message'].strip()))
            elif items and re.match(r'^\s+: \.\.\. ', raw):
                note = raw.split(': ... ', 1)[1].strip()
                items[-1].setdefault('notes', []).append(note)
        else:
            match = IVERILOG.match(raw)
            if not match:
                continue
            message = match['message'].strip()
            if match['severity'] is None:
                # Continuation (": Padding ...") or a bare located message.
                if message.startswith(':') and items and items[-1]['file'] == match['file'] \
                        and items[-1]['line'] == int(match['line']):
                    items[-1].setdefault('notes', []).append(message.lstrip(': ').strip())
                    continue
                severity = 'error' if 'syntax error' in message else 'warning'
            else:
                severity = 'error' if match['severity'] in ('error', 'sorry') else 'warning'
            items.append(dict(severity=severity, code=None, file=match['file'], line=int(match['line']),
                              column=None, message=message))
    for item in items:
        path = Path(item['file'])
        item['file'] = str((path if path.is_absolute() else Path(cwd) / path).resolve())
    return items


def context(path, line):
    try:
        lines = Path(path).read_text(errors='replace').splitlines()
    except OSError:
        return []
    start, end = max(1, line - CONTEXT), min(len(lines), line + CONTEXT)
    return [dict(line=n, text=lines[n-1], marker=n == line) for n in range(start, end + 1)]


def lint(files, *, top=None, include_dirs=(), defines=None, tool='auto', limit=10, timeout=60, cwd=None):
    if not files:
        raise LintError('lint requires at least one source file')
    if limit < 1:
        raise LintError('lint: --max must be positive')
    missing = [str(f) for f in files if not Path(f).is_file()]
    if missing:
        raise LintError(f'{missing[0]}:0: source file not found')
    cwd = Path(cwd or Path.cwd())
    name, executable = select_tool(tool)
    cmd = command(name, executable, files, top, include_dirs, defines or {})
    try:
        run = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        raise LintError(f'lint: {name} exceeded {timeout} s') from exc
    output = run.stdout + '\n' + run.stderr
    items = parse(name, output, cwd)
    if run.returncode != 0 and not items:
        tail = ' | '.join(l for l in output.strip().splitlines()[-3:])
        raise LintError(f'lint: {name} failed (exit {run.returncode}) without located diagnostics: {tail}')
    unique, seen = [], set()
    for item in items:
        key = (item['file'], item['line'], item['code'], item['message'])
        if key not in seen:
            seen.add(key)
            unique.append(item)
    unique.sort(key=lambda i: (i['severity'] != 'error', i['file'], i['line'], i['column'] or 0))
    shown = unique[:limit]
    for item in shown:
        item['context'] = context(item['file'], item['line'])
    errors = sum(1 for i in unique if i['severity'] == 'error')
    notes = []
    if errors and name == 'verilator':
        notes.append('Verilator stops before later checks (e.g. width) when elaboration errors exist; '
                     'rerun after fixing these to see remaining warnings.')
    return dict(status='ok', tool=name, command=cmd, clean=not unique,
                errors=errors, warnings=len(unique) - errors,
                total=len(unique), shown=len(shown), truncated=max(0, len(unique) - len(shown)),
                diagnostics=shown, notes=notes)
