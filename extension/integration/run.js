// VS Code integration acceptance for the rtlviz extension (P4/P7/P10 commands).
// Launched by integration/launch.cjs through VS Code's --extensionTestsPath.
// It drives the real commands in a real extension host and records results.
const vscode = require('vscode');
const fs = require('node:fs');
const path = require('node:path');

const sleep = ms => new Promise(r => setTimeout(r, ms));
async function waitFor(fn, ms, label) {
  const end = Date.now() + ms;
  while (Date.now() < end) {
    const value = await fn();
    if (value) { return value; }
    await sleep(500);
  }
  throw new Error(`timeout waiting for ${label}`);
}
function newest(dir, filter, since) {
  if (!fs.existsSync(dir)) { return undefined; }
  return fs.readdirSync(dir).map(n => path.join(dir, n))
    .filter(f => fs.statSync(f).isFile() && filter(f) && fs.statSync(f).mtimeMs >= since)
    .sort((a, b) => fs.statSync(b).mtimeMs - fs.statSync(a).mtimeMs)[0];
}

exports.run = async function run() {
  const ws = vscode.workspace.workspaceFolders[0].uri.fsPath;
  const out = path.join(ws, 'docs', 'rtlviz');
  const results = { started: new Date().toISOString(), steps: [] };
  const record = (step, ok, detail) => {
    results.steps.push({ step, ok, ...detail });
    fs.writeFileSync(path.join(ws, 'integration-results.json'), JSON.stringify(results, null, 2));
  };
  const screenshot = async name => {
    const request = path.join(ws, 'shot-request.txt');
    fs.writeFileSync(request, name);
    await waitFor(() => !fs.existsSync(request), 30000, 'screenshot').catch(() => undefined);
  };
  const open = async (file, line, column) => {
    const doc = await vscode.workspace.openTextDocument(path.join(ws, file));
    const editor = await vscode.window.showTextDocument(doc, vscode.ViewColumn.One);
    const pos = new vscode.Position(line, column);
    editor.selection = new vscode.Selection(pos, pos);
    return editor;
  };
  const step = async (name, fn) => {
    try { record(name, true, await fn()); } catch (error) { record(name, false, { error: String(error) }); }
  };

  await vscode.extensions.getExtension('rtlviz.rtlviz')?.activate().catch(() => undefined);
  // A fresh test profile may show first-run onboarding; close what can be closed.
  for (const id of ['workbench.action.closeAllEditors', 'notifications.clearAll', 'workbench.action.closeAuxiliaryBar']) {
    await vscode.commands.executeCommand(id).then(undefined, () => undefined);
  }
  await sleep(1500);

  await step('showArchitecture two_stage (P4)', async () => {
    const since = Date.now(); const editor = await open('two_stage.sv', 0, 0);
    await vscode.commands.executeCommand('rtlviz.showArchitecture', editor.document.uri, 'two_stage');
    const page = await waitFor(() => newest(out, f => f.endsWith('.md') && /module: "two_stage"/.test(fs.readFileSync(f, 'utf8')), since), 180000, 'two_stage page');
    const text = fs.readFileSync(page, 'utf8');
    await sleep(4000); await screenshot('01-architecture-two_stage');
    return { page: path.basename(page), has_mermaid: text.includes('```mermaid'), misaligned: text.includes('misaligned') };
  });

  await step('showDrivers b (P7 cone)', async () => {
    const since = Date.now(); const editor = await open('two_stage.sv', 10, 6);  // on "b" in "b <= a * z;"
    await vscode.commands.executeCommand('rtlviz.showDrivers');
    const page = await waitFor(() => newest(path.join(out, 'queries'), f => /cone/.test(path.basename(f)), since), 180000, 'cone page');
    await sleep(4000); await screenshot('02-cone-b');
    return { page: path.basename(page), editor: path.basename(editor.document.fileName) };
  });

  await step('tracePath x -> b (P7 path, quick pick)', async () => {
    const since = Date.now(); await open('two_stage.sv', 2, 4);
    const original = vscode.window.showQuickPick; const picks = [];
    vscode.window.showQuickPick = async (items, options) => {
      const choice = String(options?.title).includes('from') ? 'x' : 'b'; picks.push([options?.title, choice]); return choice;
    };
    try {
      await vscode.commands.executeCommand('rtlviz.tracePath');
      const page = await waitFor(() => newest(path.join(out, 'queries'), f => /path-x-b/.test(path.basename(f)), since), 180000, 'path page');
      const text = fs.readFileSync(page, 'utf8');
      await sleep(4000); await screenshot('03-path-x-b');
      return { page: path.basename(page), picks, delay_2: /\b2\b/.test(text), misaligned: text.includes('misaligned') };
    } finally { vscode.window.showQuickPick = original; }
  });

  await step('checkWarnings cdc_acc (P10 diagnostics)', async () => {
    const editor = await open('cdc_acc.sv', 1, 0);
    await vscode.commands.executeCommand('rtlviz.checkWarnings');
    const diags = await waitFor(() => {
      const d = vscode.languages.getDiagnostics(editor.document.uri).filter(x => x.source === 'rtlviz');
      return d.length ? d : undefined;
    }, 180000, 'rtlviz diagnostics');
    await sleep(2000); await vscode.commands.executeCommand('workbench.actions.view.problems'); await sleep(2000);
    await screenshot('04-warnings-cdc_acc');
    return { diagnostics: diags.map(d => ({ line: d.range.start.line + 1, severity: d.severity, message: d.message.slice(0, 160) })) };
  });

  await step('generateAll + openIndex (P4)', async () => {
    const since = Date.now(); await open('two_stage.sv', 0, 0);
    await vscode.commands.executeCommand('rtlviz.generateAll');
    await waitFor(() => newest(out, f => path.basename(f) === 'index.md', since), 240000, 'index.md');
    await vscode.commands.executeCommand('rtlviz.openIndex');
    await sleep(4000); await screenshot('05-index');
    return { index: true };
  });

  results.finished = new Date().toISOString();
  record('done', results.steps.every(s => s.ok), {});
};
