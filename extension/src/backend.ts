import { spawn } from 'node:child_process';

/** VS Code OutputChannel satisfies this interface; unit tests need no vscode. */
export interface Output { append(text: string): void }
export interface Warning {
  file?: string; line?: number; severity?: string; code?: string; kind?: string; msg?: string; message?: string; location?: string;
}
export interface CliResult {
  status: 'ok' | 'error';
  ports?: string[];
  primary?: string;
  pages?: Record<string, string>;
  stale?: boolean;
  based_on_revision?: string | null;
  current_revision?: string | null;
  changed_files?: string[];
  warnings?: (Warning | string)[];
  stage?: string;
  message?: string;
  file?: string;
  line?: number;
}
function record(value: unknown): value is Record<string, unknown> {
  return value !== null && typeof value === 'object' && !Array.isArray(value);
}
export function parseResult(stdout: string, exitCode: number | null): CliResult {
  let value: unknown;
  try { value = JSON.parse(stdout.trim()); }
  catch { throw new Error('rtlviz stdout must contain exactly one JSON object. See Output → rtlviz.'); }
  if (!record(value) || !['ok', 'error'].includes(String(value.status))) {
    throw new Error('Invalid rtlviz JSON status.');
  }
  const portResult = value.status === 'ok' && Array.isArray(value.ports) && value.ports.every(p => typeof p === 'string');
  const warningResult = value.status === 'ok' && value.command === 'warnings' &&
    Array.isArray(value.warnings) && Array.isArray(value.registers);
  if (value.status === 'ok' && value.command === 'warnings' && (!warningResult || exitCode !== 0)) {
    throw new Error('Invalid warnings result or nonzero exit status.');
  }
  if (value.status === 'ok' && portResult && exitCode !== 0) { throw new Error('Port query failed.'); }
  if (value.status === 'ok' && !portResult && !warningResult && (exitCode !== 0 || typeof value.primary !== 'string' ||
      !record(value.pages) || !Object.values(value.pages).every(p => typeof p === 'string') ||
      value.stale !== false || typeof value.based_on_revision !== 'string' ||
      typeof value.current_revision !== 'string' || !Array.isArray(value.changed_files) ||
      !value.changed_files.every(p => typeof p === 'string') || !Array.isArray(value.warnings))) {
    throw new Error('Invalid rtlviz success result or nonzero exit status.');
  }
  if (value.status === 'error' && typeof value.message !== 'string') {
    throw new Error('Invalid rtlviz failure result: missing message.');
  }
  if (value.status === 'error' && (exitCode === 0 || exitCode === null)) {
    throw new Error('rtlviz failure result requires a nonzero exit status.');
  }
  if (value.warnings !== undefined && (!Array.isArray(value.warnings) ||
      !value.warnings.every(warning => typeof warning === 'string' || record(warning)))) { throw new Error('Invalid rtlviz warnings.'); }
  return value as unknown as CliResult;
}

export interface GenerateOptions {
  largeDesigns?: boolean;
  editedFile?: string;
  fullDesignRefresh?: boolean;
  warnings?: boolean;
  query?: QueryOptions;
  files?: string[];
  module?: string;
  top?: string;
  config?: string;
  outDir: string;
  yosysPath: string;
  maxDiagramNodes: number;
}
export interface QueryOptions {
  kind: 'path' | 'cone' | 'load';
  source?: string;
  target?: string;
  listPorts?: boolean;
}
// v1's simple timeout; independent of the five-second PID performance target.
export const MODULE_TIMEOUT_SECONDS = 60;
export function buildArgs(options: GenerateOptions): string[] {
  if (!options.config && (!options.files?.length || !(options.module || options.top))) {
    throw new Error('Select a module, or provide rtlviz.yaml with files and top.');
  }
  if (!Number.isInteger(options.maxDiagramNodes) || options.maxDiagramNodes < 1) {
    throw new Error('rtlviz.maxDiagramNodes must be a positive integer.');
  }
  const args = ['-m', 'rtlviz', options.warnings ? 'warnings' : options.query?.kind ?? 'gen'];
  if (options.config) { args.push('--config', options.config); }
  if (options.module) { args.push(options.warnings ? '--top' : '--module', options.module); }
  if (options.top) { args.push('--top', options.top); }
  if (!options.warnings) { args.push('--out', options.outDir); }
  args.push('--yosys', options.yosysPath, '--timeout', String(MODULE_TIMEOUT_SECONDS));
  if (!options.warnings) { args.push('--max-diagram-nodes', String(options.maxDiagramNodes)); }
  if (options.largeDesigns) { args.push('--large-designs'); }
  if (options.editedFile) { args.push('--edited-file', options.editedFile); }
  const query = options.query;
  if (query?.listPorts) { args.push('--list-ports'); }
  else if (query) {
    if (!query.target || (query.kind === 'path' && !query.source)) { throw new Error('Select query endpoints.'); }
    if (query.kind === 'path') { args.push('--from', query.source!, '--to', query.target); }
    else { args.push('--of', query.target); }
  }
  if (options.files?.length) { args.push('--', ...options.files); }
  return args;
}

export class Cancelled extends Error {
  constructor() { super('rtlviz run cancelled'); }
}

/** Windows path to a path inside a WSL distro: \\wsl.localhost\D\x -> /x, C:\x -> /mnt/c/x. */
export function toWslPath(value: string): string {
  const unc = /^\\\\wsl(?:\.localhost|\$)\\[^\\]+\\?(.*)$/i.exec(value);
  if (unc) { return '/' + unc[1].replace(/\\/g, '/'); }
  const drive = /^([A-Za-z]):[\\/](.*)$/.exec(value);
  if (drive) { return `/mnt/${drive[1].toLowerCase()}/${drive[2].replace(/\\/g, '/')}`; }
  return value;
}

/** WSL path to a Windows path: /mnt/c/x -> C:\x; other absolute -> \\wsl.localhost\D\x. */
export function fromWslPath(value: string, distro: string): string {
  const drive = /^\/mnt\/([a-z])\/(.*)$/.exec(value);
  if (drive) { return `${drive[1].toUpperCase()}:\\${drive[2].replace(/\//g, '\\')}`; }
  if (/^\/(home|root|tmp|opt|usr|var|srv)\//.test(value)) {
    return `\\\\wsl.localhost\\${distro}${value.replace(/\//g, '\\')}`;
  }
  return value;
}

function mapPaths<T>(value: T, distro: string): T {
  if (typeof value === 'string') { return fromWslPath(value, distro) as T; }
  if (Array.isArray(value)) { return value.map(item => mapPaths(item, distro)) as T; }
  if (value && typeof value === 'object') {
    return Object.fromEntries(Object.entries(value).map(([k, v]) => [k, mapPaths(v, distro)])) as T;
  }
  return value;
}

/** Process to start: python directly, or python inside a WSL distro with translated path arguments. */
export function backendCommand(python: string, args: string[], wslDistro?: string): { command: string; args: string[] } {
  if (!wslDistro) { return { command: python, args }; }
  return { command: 'wsl.exe', args: ['-d', wslDistro, '--', python, ...args.map(toWslPath)] };
}

/** Resolve only after process exit; callers serialize runs to the same output. */
export function runBackend(python: string, options: GenerateOptions, cwd: string,
  output: Output, signal: AbortSignal, wslDistro?: string): Promise<CliResult> {
  const backend = backendCommand(python, buildArgs(options), wslDistro);
  const args = backend.args;
  if (signal.aborted) { return Promise.reject(new Cancelled()); }
  output.append(`\nrtlviz: ${JSON.stringify([backend.command, ...args])}\n`);
  return new Promise((resolve, reject) => {
    const grouped = process.platform !== 'win32';
    const child = spawn(backend.command, args, { cwd, shell: false, detached: grouped,
      windowsHide: true, stdio: ['ignore', 'pipe', 'pipe'] });
    let stdout = '';
    let spawnError: Error | undefined;
    let timedOut = false;
    let stopped = false;
    let escalation: ReturnType<typeof setTimeout> | undefined;
    const kill = (kind: NodeJS.Signals) => {
      try {
        if (grouped && child.pid) { process.kill(-child.pid, kind); }
        else { child.kill(kind); }
      } catch (error) {
        if ((error as NodeJS.ErrnoException).code !== 'ESRCH') { output.append(`Cancellation: ${String(error)}\n`); }
      }
    };
    const stop = () => {
      if (stopped) { return; }
      stopped = true;
      kill('SIGTERM');
      escalation = setTimeout(() => kill('SIGKILL'), 1000);
    };
    signal.addEventListener('abort', stop, { once: true });
    // Python enforces the per-module Yosys timeout and writes failure metadata.
    // This guard also bounds hangs outside Yosys (rendering or lock acquisition).
    const watchdogSeconds = options.fullDesignRefresh ? 905 : MODULE_TIMEOUT_SECONDS + 5;
    const watchdog = setTimeout(() => { timedOut = true; stop(); }, watchdogSeconds * 1000);
    child.stdout.setEncoding('utf8');
    child.stderr.setEncoding('utf8');
    child.stdout.on('data', (data: string) => { stdout += data; });
    child.stderr.on('data', (data: string) => output.append(data));
    child.on('error', error => { spawnError = error; });
    child.on('close', code => {
      clearTimeout(watchdog);
      if (escalation) { clearTimeout(escalation); }
      // Also remove orphaned Yosys children before a newer publisher can start.
      if (stopped && grouped) { kill('SIGKILL'); }
      signal.removeEventListener('abort', stop);
      if (signal.aborted) { reject(new Cancelled()); return; }
      if (timedOut) { reject(new Error(`rtlviz timed out after ${watchdogSeconds}s (module limit ${MODULE_TIMEOUT_SECONDS}s).`)); return; }
      if (spawnError) { reject(spawnError); return; }
      try { const parsed = parseResult(stdout, code); resolve(wslDistro ? mapPaths(parsed, wslDistro) : parsed); }
      catch (error) { output.append(`Invalid stdout:\n${stdout}\n`); reject(error); }
    });
  });
}
