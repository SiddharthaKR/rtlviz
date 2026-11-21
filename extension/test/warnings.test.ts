import { strict as assert } from 'node:assert';
import { buildArgs, parseResult } from '../src/backend';
import { diagnosticItems } from '../src/warnings';

describe('P10 source diagnostics', () => {
  it('preserves source lines, severity and assumptions, omitting unknown locations', () => {
    const items = diagnosticItems([
      { kind: 'cdc', severity: 'warning', file: 'a.sv', line: 12, message: 'crossing' },
      { kind: 'clock_group', severity: 'info', file: 'a.sv', line: 3,
        message: 'equivalent; assumed (clock_groups: sys)' },
      { kind: 'comb_loop', severity: 'error', file: 'b.sv', line: 8, message: 'loop' },
      { message: 'no source' }, { file: 'a.sv', line: 0 }, { file: 'a.sv', line: 1.5 }
    ]);
    assert.deepEqual(items, [
      { file: 'a.sv', line: 11, message: 'crossing', severity: 'warning', code: 'cdc' },
      { file: 'a.sv', line: 2, message: 'equivalent; assumed (clock_groups: sys)', severity: 'info', code: 'clock_group' },
      { file: 'b.sv', line: 7, message: 'loop', severity: 'error', code: 'comb_loop' }
    ]);
  });
  it('requests Python warnings and accepts its single JSON response', () => {
    const args = buildArgs({ warnings: true, files: ['/a dir/a.sv'], module: 'm', outDir: '/out',
      yosysPath: 'yosys', maxDiagramNodes: 30 });
    assert.equal(args[2], 'warnings');
    assert.ok(args.includes('--top'));
    assert.ok(!args.includes('--module'));
    assert.ok(!args.includes('--max-diagram-nodes'));
    assert.deepEqual(args.slice(-2), ['--', '/a dir/a.sv']);
    const stdout = '{"status":"ok","command":"warnings","warnings":[],"registers":[]}';
    assert.deepEqual(parseResult(stdout, 0).warnings, []);
    assert.throws(() => parseResult(stdout, 1));
    assert.throws(() => parseResult('{"status":"ok","command":"warnings"}', 0));
  });
  it('discloses approximate source locations in diagnostic text', () => {
    const items = diagnosticItems([{ file: 'a.sv', line: 20, severity: 'warning', message: 'MSB drop',
      location: 'approximate (procmux source)' }]);
    assert.equal(items[0].message, 'MSB drop [location: approximate (procmux source)]');
  });
});
