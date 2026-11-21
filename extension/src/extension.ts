import * as vscode from 'vscode';
import * as path from 'node:path';
import { promises as fs } from 'node:fs';
import { buildArgs, runBackend } from './backend';
import type { CliResult, GenerateOptions, Warning } from './backend';
import { moduleAtLine, moduleDeclarations } from './codelens';
import { LatestRun } from './scheduler';
import { extendMarkdownIt, previews } from './preview';
import type { PreviewState } from './preview';
import { selectedSignal, tracePorts } from './queries';
import type { QueryOptions } from './backend';
import { diagnosticItems } from './warnings';
import { refreshEdited } from './editRefresh';

interface Selection { root: vscode.WorkspaceFolder; source: vscode.Uri; module?: string; all: boolean; query?: QueryOptions; warnings?: boolean }
interface JobResult { result: CliResult; selection: Selection }
const isRtl = (uri: vscode.Uri) => /\.(?:sv|v|svh|vh)$/i.test(uri.path);

export function activate(context: vscode.ExtensionContext): { extendMarkdownIt: typeof extendMarkdownIt } {
  const output = vscode.window.createOutputChannel('rtlviz');
  const status = vscode.window.createStatusBarItem(vscode.StatusBarAlignment.Left, 10);
  status.command = 'rtlviz.showOutput';
  const warnings = vscode.languages.createDiagnosticCollection('rtlviz');
  const failures = vscode.languages.createDiagnosticCollection('rtlviz errors');
  const changed = new Set<string>();
  let selection: Selection | undefined;
  let primary: string | undefined;
  let publishedAt: number | undefined;
  let basedOn: string | null = null;
  let overlayFile: string | undefined;
  const progressUri = vscode.Uri.parse('rtlviz:/analysis.md');
  const progressChanged = new vscode.EventEmitter<vscode.Uri>();
  let progressText = '# rtlviz\n\nAnalysis in progress\n\nbased_on_revision: null\n';
  const refresh = () => { void vscode.commands.executeCommand('markdown.preview.refresh'); };
  const preview = async (uri: vscode.Uri) => { await vscode.commands.executeCommand('markdown.showPreviewToSide', uri); };
  const config = (uri: vscode.Uri) => vscode.workspace.getConfiguration('rtlviz', uri);
  const outDir = (s: Selection) => path.resolve(s.root.uri.fsPath, config(s.source).get<string>('outputDir', 'docs/rtlviz'));
  const setError = (message: string) => {
    output.appendLine(message); output.show(true);
    status.text = '$(error) rtlviz'; status.tooltip = message + '\nClick to open Output → rtlviz'; status.show();
  };
  const overlay = (error?: string, waiting = false) => {
    if (overlayFile) { previews.delete(overlayFile); }
    const state: PreviewState = { basedOn, changedFiles: [...changed], publishedAt, error, waiting };
    if (primary) { overlayFile = primary; previews.set(primary, state); }
    else {
      // No synthetic facts and no invented revision hashes on first use.
      progressText = error ? `# rtlviz\n\nAnalysis failed\n\nbased_on_revision: null\n\n\`\`\`text\n${error.replace(/```/g, "'''")}\n\`\`\`\n` :
        `# rtlviz\n\n${waiting ? 'Analysis required' : 'Analysis in progress'}\n\nbased_on_revision: null\n`;
      progressChanged.fire(progressUri);
      void preview(progressUri);
    }
    refresh();
  };
  const markDiagnosticsStale = () => {
    warnings.forEach((uri, diagnostics) => {
      if (changed.has(uri.fsPath)) { warnings.delete(uri); }
      else { warnings.set(uri, diagnostics.map(d => {
        const copy = new vscode.Diagnostic(d.range, d.message.replace(/ \(stale\)$/, '') + ' (stale)', d.severity);
        copy.source = d.source; copy.code = d.code; return copy;
      })); }
    });
    failures.clear();
  };
  const setWarnings = (values: (Warning | string)[], root: string) => {
    warnings.clear();
    const groups = new Map<string, vscode.Diagnostic[]>();
    for (const value of values) { if (typeof value === 'string') { output.appendLine(`Warning: ${value}`); } }
    for (const value of diagnosticItems(values)) {
      const file = path.resolve(root, value.file);
      const line = value.line;
      const diagnostic = new vscode.Diagnostic(new vscode.Range(line, 0, line, 1),
        value.message, value.severity === 'error' ? vscode.DiagnosticSeverity.Error :
          value.severity === 'info' ? vscode.DiagnosticSeverity.Information : vscode.DiagnosticSeverity.Warning);
      diagnostic.source = 'rtlviz'; diagnostic.code = value.code;
      groups.set(file, [...(groups.get(file) ?? []), diagnostic]);
    }
    for (const [file, diagnostics] of groups) { warnings.set(vscode.Uri.file(file), diagnostics); }
  };
  const showFailureDiagnostic = (result: CliResult, root: string) => {
    if (result.file && typeof result.line === 'number') {
      const line = Math.max(0, result.line - 1);
      const diagnostic = new vscode.Diagnostic(new vscode.Range(line, 0, line, 1), result.message ?? 'Elaboration failed');
      diagnostic.source = 'rtlviz current elaboration';
      failures.set(vscode.Uri.file(path.resolve(root, result.file)), [diagnostic]);
    }
  };
  const runner = new LatestRun<JobResult>(({ result, selection: completed }) => {
    if (overlayFile) { previews.delete(overlayFile); overlayFile = undefined; }
    if (result.primary) {
      primary = path.resolve(completed.root.uri.fsPath, result.primary);
      basedOn = result.based_on_revision ?? null;
      // Python generated this page, including retained stale facts/error metadata.
      void preview(vscode.Uri.file(primary));
    }
    if (result.status === 'error') {
      if (completed.warnings) { setWarnings(result.warnings ?? [], completed.root.uri.fsPath); }
      setError(result.message ?? 'rtlviz generation failed');
      showFailureDiagnostic(result, completed.root.uri.fsPath);
      if (!result.primary && !completed.warnings) { overlay(result.message); }
    } else {
      publishedAt = Date.now(); changed.clear(); failures.clear(); status.hide();
      setWarnings(result.warnings ?? [], completed.root.uri.fsPath);
      output.appendLine(completed.warnings ? 'Published source warnings.' :
        `Generated ${result.primary} (based_on_revision ${result.based_on_revision}).`);
    }
    refresh();
  }, error => { setError(String(error)); if (!selection?.warnings) { overlay(String(error)); } });

  const optionsFor = async (s: Selection): Promise<GenerateOptions> => {
    const settings = config(s.source);
    const configFile = path.join(s.root.uri.fsPath, 'rtlviz.yaml');
    const hasConfig = await fs.stat(configFile).then(stat => stat.isFile(), () => false);
    if (s.all && !hasConfig) {
      throw new Error('Generate All requires workspace-root rtlviz.yaml with files and top. Use Show Architecture for a standalone module.');
    }
    return { warnings: s.warnings, query: s.query, config: hasConfig ? configFile : undefined,
      largeDesigns: !s.warnings && settings.get<boolean>('largeDesigns', false),
      files: hasConfig ? undefined : [s.source.fsPath], module: s.all ? undefined : s.module,
      outDir: outDir(s), yosysPath: settings.get<string>('yosysPath', 'yosys'),
      maxDiagramNodes: settings.get<number>('maxDiagramNodes', 30) };
  };
  const submit = (s: Selection, delay: number, edited?: { file: string; module: string }) => {
    if (!s.warnings) { overlay(); }
    markDiagnosticsStale();
    runner.submit(async signal => {
      const options = await optionsFor(s);
      buildArgs(options);
      const run = (request: GenerateOptions, token: AbortSignal) => runBackend(
        config(s.source).get<string>('pythonPath', 'python'), request,
        s.root.uri.fsPath, output, token, config(s.source).get<string>('wslDistro') || undefined);
      const result = edited && options.config ? await refreshEdited(options, edited.file, edited.module,
        run, fast => {
          if (fast.status === 'ok' && fast.primary && !signal.aborted) {
            primary = path.resolve(s.root.uri.fsPath, fast.primary);
            basedOn = fast.based_on_revision ?? null;
            publishedAt = Date.now();
            void preview(vscode.Uri.file(primary)); refresh();
          }
        }, signal) : await run(options, signal);
      return { result, selection: s };
    }, delay);
  };

  // Recover only presentation metadata written by Python, never reconstruct facts.
  const recoverPage = async (s: Selection): Promise<{ primary?: string; basedOn: string | null; publishedAt?: number }> => {
    const directory = outDir(s);
    const names = await fs.readdir(directory).catch(() => [] as string[]);
    for (const name of names.filter(n => n.endsWith('.md') && n !== 'index.md')) {
      const file = path.join(directory, name);
      const text = await fs.readFile(file, 'utf8');
      const module = /^module: (.+)$/m.exec(text);
      if (!module || s.all || JSON.parse(module[1]) !== s.module) { continue; }
      // Full-design pages are a different selection identity from CodeLens.
      if (!/^scope: "standalone"$/m.test(text)) { continue; }
      const revision = /^based_on_revision: (.+)$/m.exec(text);
      return { primary: file, basedOn: revision ? JSON.parse(revision[1]) as string | null : null,
        publishedAt: (await fs.stat(file)).mtimeMs };
    }
    return { primary: s.all && names.includes('index.md') ? path.join(directory, 'index.md') : undefined, basedOn: null };
  };
  let commandVersion = 0;
  const queryCommand = async (kind: 'path' | 'cone' | 'load') => {
    const editor = vscode.window.activeTextEditor;
    const root = editor && vscode.workspace.getWorkspaceFolder(editor.document.uri);
    if (!editor || !root || !isRtl(editor.document.uri)) { throw new Error('Open an RTL file in a workspace.'); }
    if (editor.document.isDirty) { throw new Error('Save the RTL file before querying its elaborated signals.'); }
    const module = moduleAtLine(editor.document.getText(), editor.selection.active.line)?.name;
    if (!module) { throw new Error('Place the cursor inside a module.'); }
    const version = ++commandVersion;
    runner.cancel();
    await runner.whenIdle();
    if (version !== commandVersion) { return; }
    const next: Selection = { root, source: editor.document.uri, module, all: false };
    if (kind === 'path') {
      const controller = new AbortController();
      context.subscriptions.push({ dispose: () => controller.abort() });
      const result = await runBackend(config(next.source).get<string>('pythonPath', 'python'),
        { ...await optionsFor(next), query: { kind: 'path', listPorts: true } }, root.uri.fsPath, output, controller.signal,
        config(next.source).get<string>('wslDistro') || undefined);
      if (version !== commandVersion) { return; }
      if (result.status === 'error') { throw new Error(result.message); }
      const query = await tracePorts(result.ports ?? [], async (ports, title) => {
        if (version !== commandVersion) { return undefined; }
        return vscode.window.showQuickPick(ports, { title });
      });
      if (!query || version !== commandVersion) { return; }
      next.query = query;
    } else {
      const range = editor.selection.isEmpty ? editor.document.getWordRangeAtPosition(editor.selection.active, /[A-Za-z_$][\w$.]*/) : editor.selection;
      next.query = { kind, target: selectedSignal(range ? editor.document.getText(range) : '') };
    }
    selection = next;
    changed.clear();
    submit(next, 0);
  };
  const choose = async (uri: vscode.Uri | undefined, module: string | undefined, all: boolean) => {
    const document = vscode.window.activeTextEditor?.document;
    const source = uri ?? document?.uri ?? vscode.workspace.workspaceFolders?.[0]?.uri;
    const root = source && vscode.workspace.getWorkspaceFolder(source);
    if (!source || !root) { throw new Error('Open an RTL file in a VS Code workspace.'); }
    if (!all && !module && document?.uri.toString() === source.toString()) {
      module = moduleAtLine(document.getText(), vscode.window.activeTextEditor?.selection.active.line ?? 0)?.name;
    }
    if (!all && !module) { throw new Error('Place the cursor inside a module or click its Show architecture CodeLens.'); }
    const version = ++commandVersion;
    runner.cancel();
    selection = undefined;
    await runner.whenIdle();
    if (version !== commandVersion) { return; }
    const next = { root, source, module, all };
    const recovered = await recoverPage(next);
    if (version !== commandVersion) { return; }
    selection = next;
    changed.clear();
    primary = recovered.primary; basedOn = recovered.basedOn; publishedAt = recovered.publishedAt;
    if (primary) { await preview(vscode.Uri.file(primary)); }
    if (version === commandVersion) { submit(next, 0); }
  };
  const command = (id: string, fn: (...args: unknown[]) => Promise<void> | void) =>
    vscode.commands.registerCommand(id, (...args: unknown[]) => Promise.resolve().then(() => fn(...args)).catch(error => setError(String(error))));

  context.subscriptions.push(output, status, warnings, failures, runner, progressChanged,
    vscode.workspace.registerTextDocumentContentProvider('rtlviz', {
      onDidChange: progressChanged.event, provideTextDocumentContent: () => progressText
    }),
    command('rtlviz.showOutput', () => { output.show(true); }),
    command('rtlviz.showArchitecture', (uri, module) => choose(uri as vscode.Uri | undefined, module as string | undefined, false)),
    command('rtlviz.generateAll', () => choose(undefined, undefined, true)),
    command('rtlviz.tracePath', () => queryCommand('path')),
    command('rtlviz.showDrivers', () => queryCommand('cone')),
    command('rtlviz.showLoads', () => queryCommand('load')),
    command('rtlviz.checkWarnings', async () => {
      const editor = vscode.window.activeTextEditor;
      const root = editor && vscode.workspace.getWorkspaceFolder(editor.document.uri);
      if (!editor || !root || !isRtl(editor.document.uri)) { throw new Error('Open an RTL file in a workspace.'); }
      if (editor.document.isDirty) { throw new Error('Save the RTL file before checking warnings.'); }
      const module = moduleAtLine(editor.document.getText(), editor.selection.active.line)?.name;
      if (!module) { throw new Error('Place the cursor inside a module.'); }
      const version = ++commandVersion; runner.cancel(); await runner.whenIdle();
      if (version !== commandVersion) { return; }
      selection = { root, source: editor.document.uri, module, all: false, warnings: true };
      changed.clear(); submit(selection, 0);
    }),
    command('rtlviz.openIndex', async () => {
      const source = vscode.window.activeTextEditor?.document.uri ?? selection?.source ?? vscode.workspace.workspaceFolders?.[0]?.uri;
      const root = source && vscode.workspace.getWorkspaceFolder(source);
      if (!source || !root) { throw new Error('Open a workspace first.'); }
      const file = path.join(outDir({ root, source, all: true }), 'index.md');
      await fs.access(file); await preview(vscode.Uri.file(file));
    }),
    vscode.languages.registerCodeLensProvider([{ scheme: 'file', pattern: '**/*.v' }, { scheme: 'file', pattern: '**/*.sv' }], {
      provideCodeLenses(document) {
        return moduleDeclarations(document.getText()).map(module => new vscode.CodeLens(
          new vscode.Range(module.line, module.character, module.line, module.character),
          { title: 'Show architecture', command: 'rtlviz.showArchitecture', arguments: [document.uri, module.name] }));
      }
    }),
    vscode.workspace.onDidSaveTextDocument(document => {
      const s = selection;
      if (!s || vscode.workspace.getWorkspaceFolder(document.uri)?.uri.toString() !== s.root.uri.toString() ||
          (!isRtl(document.uri) && path.basename(document.uri.fsPath) !== 'rtlviz.yaml')) { return; }
      changed.add(document.uri.fsPath);
      runner.cancel(); // Immediate, even before the debounce and when auto-generation is off.
      if (config(s.source).get<boolean>('autoGenerateOnSave', true)) {
        const declarations = isRtl(document.uri) ? moduleDeclarations(document.getText()) : [];
        const active = vscode.window.activeTextEditor;
        const module = active?.document.uri.toString() === document.uri.toString() ?
          moduleAtLine(document.getText(), active.selection.active.line)?.name :
          declarations.find(m => m.name === s.module)?.name ?? declarations[0]?.name;
        const edited = config(s.source).get<boolean>('largeDesigns', false) && module && !s.query && !s.warnings ?
          { file: document.uri.fsPath, module } : undefined;
        submit(s, 500, edited);
      }
      else { markDiagnosticsStale(); if (!s.warnings) { overlay(undefined, true); } }
    }),
    vscode.workspace.onDidChangeConfiguration(event => {
      if (selection && event.affectsConfiguration('rtlviz', selection.source)) { submit(selection, 0); }
    })
  );
  const ageTimer = setInterval(() => { if (previews.size) { refresh(); } }, 15000);
  context.subscriptions.push({ dispose: () => { clearInterval(ageTimer); previews.clear(); } });
  return { extendMarkdownIt };
}
