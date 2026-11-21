import { strict as assert } from 'node:assert';
import { backendCommand, fromWslPath, toWslPath } from '../src/backend';

describe('WSL backend bridge', () => {
  it('translates Windows paths into the distro', () => {
    assert.equal(toWslPath('C:\\Users\\me\\ws\\a.sv'), '/mnt/c/Users/me/ws/a.sv');
    assert.equal(toWslPath('\\\\wsl.localhost\\Ubuntu-22.04\\home\\me\\rtl\\x.v'), '/home/me/rtl/x.v');
    assert.equal(toWslPath('\\\\wsl$\\Ubuntu\\tmp\\y.v'), '/tmp/y.v');
    assert.equal(toWslPath('--top'), '--top');
    assert.equal(toWslPath('two_stage'), 'two_stage');
  });
  it('translates distro paths back for VS Code', () => {
    assert.equal(fromWslPath('/mnt/c/Users/me/ws/docs/p.md', 'U'), 'C:\\Users\\me\\ws\\docs\\p.md');
    assert.equal(fromWslPath('/home/me/rtl/docs/p.md', 'Ubuntu-22.04'),
      '\\\\wsl.localhost\\Ubuntu-22.04\\home\\me\\rtl\\docs\\p.md');
    assert.equal(fromWslPath('clk_i', 'U'), 'clk_i');
    assert.equal(fromWslPath('x2^-12', 'U'), 'x2^-12');
  });
  it('wraps python only when a distro is configured', () => {
    assert.deepEqual(backendCommand('python', ['-m', 'rtlviz']), { command: 'python', args: ['-m', 'rtlviz'] });
    assert.deepEqual(backendCommand('/venv/bin/python', ['-m', 'rtlviz', '--out', 'C:\\w\\o'], 'Ubuntu-22.04'),
      { command: 'wsl.exe', args: ['-d', 'Ubuntu-22.04', '--', '/venv/bin/python', '-m', 'rtlviz', '--out', '/mnt/c/w/o'] });
  });
});
