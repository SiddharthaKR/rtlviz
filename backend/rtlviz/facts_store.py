"""Repository-local P14 persistence and CLI adapter; no network or RTL writes."""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from .facts import ResultIdentity, build_snapshots, compare_facts
from .frontend import digest, file_hash


def _git(root, *args):
    try:
        run = subprocess.run(['git', '-C', str(root), *args], capture_output=True,
                             timeout=1.0, check=False)
        return run.stdout if run.returncode == 0 else None
    except (OSError, subprocess.TimeoutExpired):
        return None


def _cached_git(root, *args, cache=None):
    key = (str(root), *args)
    if cache is None:
        return _git(root, *args)
    if key not in cache:
        cache[key] = _git(root, *args)
    return cache[key]


def _git_head(root, *, cache=None):
    root = Path(root).resolve()
    result = _cached_git(root, 'rev-parse', '--show-toplevel', 'HEAD', cache=cache)
    if result is not None:
        lines = result.decode().splitlines()
        if len(lines) == 2:
            return Path(lines[0]).resolve(), lines[1]
    return root, None


def git_provenance(root, manifest, *, cache=None):
    """Commit attribution is optional; HEAD baseline eligibility requires evidence.

    Compare bytes with git objects, not index/stat heuristics. Includes/stubs
    outside the repository cannot be proven to belong to this commit.
    """
    root, commit = _git_head(root, cache=cache)
    if commit is None:
        return dict(git_commit=None, matches_commit=False)
    matched = bool(manifest)
    for path, expected in manifest.items():
        try:
            relative = Path(path).resolve().relative_to(root).as_posix()
        except ValueError:
            matched = False
            break
        content = _cached_git(root, 'show', f'{commit}:{relative}', cache=cache)
        if content is None or sha256(content).hexdigest() != expected:
            matched = False
            break
    return dict(git_commit=commit, matches_commit=matched)


def _write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        temporary = Path(stream.name)
        stream.write((json.dumps(value, sort_keys=True, indent=2) + '\n').encode())
    try:
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def _workspace_snapshot(snapshot):
    manifest = snapshot.get('input_manifest', {})
    actual = {p: file_hash(Path(p)) if Path(p).is_file() else None for p in manifest}
    if actual != manifest:
        snapshot = deepcopy(snapshot)
        snapshot.update(fresh=False, current_revision=digest(actual))
    return snapshot


class FactsStore:
    def __init__(self, directory):
        self.directory = Path(directory).resolve()

    def entries(self):
        path = self.directory / 'index.json'
        if not path.exists():
            return []
        return json.loads(path.read_text(encoding='utf-8'))['snapshots']

    def save(self, snapshot):
        from .generate import publication_lock
        identity = ResultIdentity(**snapshot['identity'])
        path = self.directory / (identity.hash + '.json')
        with publication_lock(self.directory):
            # A failed generation cannot destroy successful historical evidence.
            if path.exists() and not snapshot.get('fresh'):
                return path
            if path.exists():
                retained = self.read(path)
                snapshot = deepcopy(snapshot)
                # Optional FSM/map requests and smaller budgets must not erase
                # complete evidence for this exact semantic/context identity.
                if retained.get('fresh'):
                    for key, evidence in retained.get('facts', {}).items():
                        candidate = snapshot['facts'].get(key, {})
                        if evidence.get('status') == 'complete' and evidence.get('fresh') is True and candidate.get('status') != 'complete':
                            snapshot['facts'][key] = evidence
                    for key, evidence in retained.get('collections', {}).items():
                        if evidence.get('status') == 'complete' and snapshot.get('collections', {}).get(key, {}).get('status') != 'complete':
                            snapshot.setdefault('collections', {})[key] = evidence
            previous = self.entries()
            commits = {c for e in previous if e['hash'] == identity.hash for c in e.get('git_commits', [])}
            commit_snapshots = {c: p for e in previous if e['hash'] == identity.hash
                                for c, p in e.get('commit_snapshots', {}).items()}
            if snapshot.get('matches_commit') and snapshot.get('git_commit'):
                commit = snapshot['git_commit']
                if not isinstance(commit, str) or len(commit) not in (40, 64) or any(c not in '0123456789abcdef' for c in commit):
                    raise ValueError(f'{self.directory}/index.json:0: invalid git commit identity')
                commits.add(commit)
                baseline = Path('commits') / commit / (identity.hash + '.json')
                if commit not in commit_snapshots:
                    _write(self.directory / baseline, snapshot)
                    commit_snapshots[commit] = baseline.as_posix()
            entries = [e for e in previous if e['hash'] != identity.hash]
            _write(path, snapshot)
            entries.append(dict(hash=identity.hash, identity=identity.to_dict(), module=snapshot['module'],
                git_commit=snapshot.get('git_commit'), git_commits=sorted(commits),
                commit_snapshots=commit_snapshots,
                matches_commit=snapshot.get('matches_commit', False)))
            _write(self.directory / 'index.json', dict(version=1, snapshots=entries))
        return path

    def read(self, path):
        path = Path(path)
        try:
            snapshot = json.loads(path.read_text(encoding='utf-8'))
            ResultIdentity(**snapshot['identity'])
            if not isinstance(snapshot['facts'], dict):
                raise ValueError('facts must be a mapping')
            if not isinstance(snapshot.get('collections', {}), dict):
                raise ValueError('collections must be a mapping')
            for evidence in [*snapshot['facts'].values(), *snapshot.get('collections', {}).values()]:
                if not isinstance(evidence, dict) or 'value' not in evidence:
                    raise ValueError('each fact requires a value/status record')
            return snapshot
        except (OSError, ValueError, KeyError, TypeError) as exc:
            raise ValueError(f'{path}:0: invalid facts snapshot: {exc}') from exc

    def latest(self, selection, *, scope_mode=None, boundary_root=None, identity=None,
               commit=None, check_workspace=False):
        entries = [e for e in self.entries() if selection in (e['identity']['instance_path'], e['module'])]
        if scope_mode:
            entries = [e for e in entries if e['identity']['scope_mode'] == scope_mode]
        if boundary_root:
            entries = [e for e in entries if e['identity']['boundary_root'] == boundary_root]
        if identity:
            entries = [e for e in entries if all(e['identity'][k] == identity[k] for k in
                ('instance_path', 'scope_mode', 'boundary_root', 'assumptions_hash'))]
        elif scope_mode is None:
            # Decision 15: prefer a fresh full-design selection by default.
            ready = []
            for entry in entries:
                snapshot = self.read(self.directory / (entry['hash'] + '.json'))
                if check_workspace:
                    snapshot = _workspace_snapshot(snapshot)
                if snapshot.get('fresh'):
                    ready.append(entry)
            full = [e for e in ready if e['identity']['scope_mode'] == 'full']
            if full:
                entries = full
            elif ready:
                entries = ready
        if commit:
            entries = [e for e in entries if commit in e.get('git_commits', []) or
                       (e.get('git_commit') == commit and e.get('matches_commit'))]
        if not entries:
            raise ValueError(f'{self.directory}/index.json:0: no facts snapshot for {selection}' +
                             (f' at commit {commit}; generate facts from clean HEAD first' if commit else ''))
        identities = {tuple(e['identity'][k] for k in
            ('instance_path', 'scope_mode', 'boundary_root', 'assumptions_hash')) for e in entries}
        if len(identities) != 1:
            raise ValueError(f'{self.directory}/index.json:0: ambiguous facts selection {selection}; '
                             'select instance path, --scope and --boundary-root or --snapshot')
        selected = entries[-1]
        path = selected.get('commit_snapshots', {}).get(commit) if commit else None
        result = self.read(self.directory / (path or (selected['hash'] + '.json')))
        if check_workspace:
            result = _workspace_snapshot(result)
        return result


def diff_snapshot(store, current, against='HEAD', *, root=None, git_cache=None):
    if str(against) == 'HEAD':
        _, head = _git_head(root or Path.cwd(), cache=git_cache)
        if head is None:
            raise ValueError(f'{store.directory}/index.json:0: HEAD unavailable; use --against <snapshot>')
        before = store.latest(current['identity']['instance_path'], identity=current['identity'],
                              commit=head)
    else:
        before = store.read(against)
    return compare_facts(before, current)


def publish_facts(design, *, directory, root=None, page_changes=False, cache_dir=None):
    """Best-effort sidecar publication must never fail inventory generation.

    Unsupported analysis is handled per fact group below. This outer boundary
    also isolates optional storage, metadata and unexpected extractor failures;
    the explicit diff command continues to report its own errors normally.
    """
    try:
        return _publish_facts(design, directory=directory, root=root,
                              page_changes=page_changes, cache_dir=cache_dir)
    except Exception as exc:
        design.pop('facts_changes', None)
        print(f'{directory}:0: facts snapshot unavailable: {exc}', file=sys.stderr)
        return []


def _publish_facts(design, *, directory, root=None, page_changes=False, cache_dir=None):
    """Called under the generation publication lock, including warm generation."""
    store = FactsStore(directory)
    root = Path(root or Path.cwd()).resolve()
    analyzer = None
    if design.get('status') == 'fresh' and all(k in design for k in
            ('semantic_request', 'input_manifest', 'inventory_environment')):
        from .query_cache import shared_analyzer
        try:
            analyzer = shared_analyzer(design, cache_dir or root / '.rtlviz/cache', timeout=30.0, reuse=True)
        except Exception:
            from .analysis.register_depth import Analyzer
            analyzer = Analyzer(design, timeout=30.0)  # Smaller modules can still complete independently.
    snapshots = build_snapshots(design, analyzer)
    pages, paths = {}, []
    git_cache = {}
    for snapshot in snapshots:
        manifest = snapshot.get('input_manifest', {})
        snapshot = _workspace_snapshot(snapshot)
        snapshot.update(git_provenance(root, manifest, cache=git_cache))
        if not snapshot['fresh']:
            snapshot['matches_commit'] = False
        paths.append(str(store.save(snapshot)))
        if page_changes:
            try:
                changes = diff_snapshot(store, snapshot, root=root, git_cache=git_cache)
                lines = list(changes['human']) or ['No comparable value changes.']
                lines += ['Skipped ' + s['fact'] + ': ' + s['reason'] for s in changes['skipped']]
            except ValueError as exc:
                lines = [str(exc)]
            identity = snapshot['identity']
            pages.setdefault(snapshot['module'], []).append(dict(
                instance_path=identity['instance_path'], scope_mode=identity['scope_mode'],
                boundary_root=identity['boundary_root'], lines=lines))
    if page_changes:
        design['facts_changes'] = pages
    else:
        design.pop('facts_changes', None)
    return paths


def run_diff(args):
    """A read-only diff command. It never silently re-elaborates or changes scope."""
    store = FactsStore(args.facts_dir)
    current = (store.read(args.snapshot) if args.snapshot else store.latest(args.module,
        scope_mode=args.scope, boundary_root=args.boundary_root, check_workspace=True))
    if args.module not in (current['identity']['instance_path'], current['module']):
        raise ValueError(f'{args.snapshot}:0: snapshot does not select {args.module}')
    for flag, expected, key in (('--scope', args.scope, 'scope_mode'),
                                ('--boundary-root', args.boundary_root, 'boundary_root')):
        if expected and current['identity'][key] != expected:
            raise ValueError(f'{args.snapshot}:0: {flag} does not match snapshot {key}')
    result = diff_snapshot(store, current, args.against)
    return result
