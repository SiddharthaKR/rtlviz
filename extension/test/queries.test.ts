import { strict as assert } from 'node:assert';
import { buildArgs, parseResult } from '../src/backend';
import { selectedSignal, tracePorts } from '../src/queries';

describe('v1 signal queries', () => {
  const base = { files: ['/a dir/a.sv'], module: 'm', outDir: '/out', yosysPath: 'yosys', maxDiagramNodes: 5 };
  it('constructs literal path, cone and load argv', () => {
    const args = buildArgs({ ...base, query: { kind: 'path', source: 'a', target: 'u.y' } });
    assert.equal(args[2], 'path');
    assert.deepEqual(args.slice(-6), ['--from', 'a', '--to', 'u.y', '--', '/a dir/a.sv']);
    for (const kind of ['cone', 'load'] as const) {
      const result = buildArgs({ ...base, query: { kind, target: 'x' } });
      assert.equal(result[2], kind);
      assert.deepEqual(result.slice(-4), ['--of', 'x', '--', '/a dir/a.sv']);
    }
  });
  it('gets quick-pick ports from the backend, with cancellation at either pick', async () => {
    const prompts: string[] = [];
    const result = await tracePorts(['a', 'b'], async (ports, title) => {
      assert.deepEqual(ports, ['a', 'b']); prompts.push(title);
      return prompts.length === 1 ? 'a' : 'b';
    });
    assert.deepEqual(result, { kind: 'path', source: 'a', target: 'b' });
    assert.equal(prompts.length, 2);
    assert.equal(await tracePorts(['a'], async () => undefined), undefined);
    let calls = 0;
    assert.equal(await tracePorts(['a'], async () => ++calls === 1 ? 'a' : undefined), undefined);
  });
  it('uses selected identifiers, rejecting expressions instead of parsing RTL', () => {
    assert.equal(selectedSignal(' u.data '), 'u.data');
    assert.equal(selectedSignal('\\escaped.name '), '\\escaped.name');
    assert.throws(() => selectedSignal('a + b'));
    assert.throws(() => selectedSignal(''));
  });
  it('validates the backend port response and failures', () => {
    assert.deepEqual(parseResult('{"status":"ok","ports":["a","b"]}', 0).ports, ['a', 'b']);
    assert.throws(() => parseResult('{"status":"ok","ports":[1]}', 0));
    assert.throws(() => parseResult('{"status":"ok","ports":["a"]}', 1));
    assert.ok(buildArgs({ ...base, query: { kind: 'path', listPorts: true } }).includes('--list-ports'));
  });
});
