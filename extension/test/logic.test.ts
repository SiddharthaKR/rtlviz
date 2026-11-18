import { strict as assert } from 'node:assert';
import { buildArgs, parseResult } from '../src/backend';
import { moduleDeclarations, moduleAtLine } from '../src/codelens';
import { LatestRun } from '../src/scheduler';
import type { Clock } from '../src/scheduler';

describe('one-shot CLI contract', () => {
  const ok = { status: 'ok', primary: '/out/a.md', pages: { a: '/out/a.md' },
    stale: false, based_on_revision: 'abc', current_revision: 'abc', changed_files: [], warnings: [] };
  it('accepts the actual pages map and surrounding whitespace', () => {
    assert.deepEqual(parseResult(`\n${JSON.stringify(ok)}\n`, 0), ok);
  });
  it('accepts a located failure without any prior result', () => {
    assert.equal(parseResult('{"status":"error","stage":"yosys","message":"bad","file":"x.v","line":2}', 1).status, 'error');
  });
  it('accepts the current backend string warnings as well as located warnings', () => {
    const value = { ...ok, warnings: ['read_verilog fallback', { file: 'a.v', line: 2, msg: 'width' }] };
    assert.deepEqual(parseResult(JSON.stringify(value), 0), value);
  });
  it('rejects extra stdout, arrays, multiple objects and invalid success fields', () => {
    for (const text of ['log\n' + JSON.stringify(ok), '{}\n{}', '[]', 'null',
      JSON.stringify({ ...ok, pages: ['a.md'] }), JSON.stringify({ ...ok, primary: 2 }),
      JSON.stringify({ ...ok, stale: true }), JSON.stringify({ ...ok, warnings: [null] })]) {
      assert.throws(() => parseResult(text, 0));
    }
    assert.throws(() => parseResult(JSON.stringify(ok), 1));
    assert.throws(() => parseResult('{"status":"error"}', 0));
  });
  it('constructs literal argv for single-file standalone module, without --json', () => {
    assert.deepEqual(buildArgs({ files: ['/a dir/-x.sv'], module: 'pid', outDir: '/out dir',
      yosysPath: '/tools/yosys', maxDiagramNodes: 30 }),
    ['-m', 'rtlviz', 'gen', '--module', 'pid', '--out', '/out dir', '--yosys', '/tools/yosys',
      '--timeout', '60', '--max-diagram-nodes', '30', '--', '/a dir/-x.sv']);
  });
  it('uses config files without overriding configured file list/top for generateAll', () => {
    const args = buildArgs({ config: '/project/rtlviz.yaml', outDir: '/out', yosysPath: 'yosys', maxDiagramNodes: 12 });
    assert.deepEqual(args.slice(0, 5), ['-m', 'rtlviz', 'gen', '--config', '/project/rtlviz.yaml']);
    assert.ok(!args.includes('--module'));
    assert.ok(!args.includes('--top'));
    assert.ok(!args.includes('--'));
  });
  it('rejects requests lacking inputs and invalid presentation limits', () => {
    assert.throws(() => buildArgs({ outDir: '.', yosysPath: 'yosys', maxDiagramNodes: 30 }));
    assert.throws(() => buildArgs({ files: ['a.v'], module: 'm', outDir: '.', yosysPath: 'yosys', maxDiagramNodes: 0 }));
  });
});

describe('module CodeLens placement', () => {
  it('finds declarations on their module line, including lifetime and escaped names', () => {
    const source = '// module fake;\n/* module no; */\n  module automatic pid #(parameter W=1)();\nendmodule\nmodule \\escaped.name (); endmodule\nmodule\n static other();\nendmodule';
    assert.deepEqual(moduleDeclarations(source), [
      { name: 'pid', line: 2, character: 2 }, { name: '\\escaped.name', line: 4, character: 0 },
      { name: 'other', line: 5, character: 0 }
    ]);
    assert.equal(moduleAtLine(source, 3)?.name, 'pid');
    assert.equal(moduleAtLine(source, 0), undefined);
  });
  it('ignores strings and comments while preserving positions', () => {
    assert.deepEqual(moduleDeclarations('/* multi\nmodule bad;\n*/\nmodule real;\ninitial $display("module fake;");\nendmodule'),
      [{ name: 'real', line: 3, character: 0 }]);
  });
});

class FakeClock implements Clock {
  now = 0;
  jobs = new Map<number, { at: number; fn: () => void }>();
  id = 0;
  setTimeout(fn: () => void, ms: number): number { this.jobs.set(++this.id, { at: this.now + ms, fn }); return this.id; }
  clearTimeout(id: unknown): void { this.jobs.delete(id as number); }
  tick(ms: number): void {
    this.now += ms;
    for (const [id, job] of this.jobs) { if (job.at <= this.now) { this.jobs.delete(id); job.fn(); } }
  }
}
const flush = async () => { for (let i = 0; i < 12; i++) { await Promise.resolve(); } };

describe('latest run debounce and cancellation', () => {
  it('debounces 500 ms and only starts the latest save', async () => {
    const clock = new FakeClock(); const delivered: number[] = []; let starts = 0;
    const runner = new LatestRun<number>(n => { delivered.push(n); }, () => assert.fail('unexpected failure'), clock);
    runner.submit(async () => { starts++; return 1; });
    clock.tick(499); await flush(); assert.equal(starts, 0);
    runner.submit(async () => { starts++; return 2; });
    clock.tick(499); await flush(); assert.equal(starts, 0);
    clock.tick(1); await flush(); assert.equal(starts, 1); assert.deepEqual(delivered, [2]);
  });
  it('aborts immediately, waits for exit, and discards a late result', async () => {
    const clock = new FakeClock(); const delivered: number[] = []; let signal!: AbortSignal;
    let finish!: (value: number) => void; let nextStarted = false;
    const runner = new LatestRun<number>(n => { delivered.push(n); }, () => assert.fail('unexpected failure'), clock);
    runner.submit(s => { signal = s; return new Promise(resolve => { finish = resolve; }); }, 0);
    clock.tick(0); await flush();
    runner.submit(async () => { nextStarted = true; return 2; });
    assert.equal(signal.aborted, true);
    let idle = false;
    const settled = runner.whenIdle().then(() => { idle = true; });
    await flush(); assert.equal(idle, false);
    clock.tick(500); await flush(); assert.equal(nextStarted, false);
    finish(1); await settled; await flush(); assert.deepEqual(delivered, [2]);
  });
  it('reports current failures, ignores cancelled failures and disposes pending work', async () => {
    const clock = new FakeClock(); const errors: string[] = [];
    const runner = new LatestRun<number>(() => assert.fail('unexpected result'), e => { errors.push(String(e)); }, clock);
    runner.submit(async () => { throw new Error('current'); }, 0); clock.tick(0); await flush();
    assert.deepEqual(errors, ['Error: current']);
    let reject!: (e: Error) => void;
    runner.submit(() => new Promise((_resolve, fail) => { reject = fail; }), 0); clock.tick(0); await flush();
    runner.cancel(); reject(new Error('obsolete')); await flush(); assert.equal(errors.length, 1);
    runner.submit(async () => { throw new Error('disposed'); }); runner.dispose(); clock.tick(500); await flush();
    assert.equal(errors.length, 1);
  });
});
