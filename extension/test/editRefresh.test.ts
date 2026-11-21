import { strict as assert } from 'node:assert';
import { refreshEdited } from '../src/editRefresh';
import { buildArgs } from '../src/backend';
import type { CliResult, GenerateOptions } from '../src/backend';

const base: GenerateOptions = { config: '/p/rtlviz.yaml', module: 'selected', outDir: '/p/pages',
  yosysPath: 'yosys', maxDiagramNodes: 30 };
const result = (primary: string): CliResult => ({ status: 'ok', primary });

describe('P6 edited-module-first refresh', () => {
  it('publishes the fast result before starting a full configuration request', async () => {
    const order: string[] = [];
    const requests: GenerateOptions[] = [];
    const full = await refreshEdited(base, '/p/child.sv', 'child', async request => {
      requests.push(request); order.push(request.editedFile ? 'fast' : 'full');
      return result(request.editedFile ? '/p/pages/edited/child.md' : '/p/pages/top.md');
    }, fast => { order.push('published ' + fast.primary); }, new AbortController().signal);
    assert.deepEqual(order, ['fast', 'published /p/pages/edited/child.md', 'full']);
    assert.equal(full.primary, '/p/pages/top.md');
    assert.equal(requests[0].module, 'child');
    assert.equal(requests[1].module, undefined);
    assert.equal(requests[1].config, base.config);
    assert.ok(buildArgs(requests[0]).includes('--edited-file'));
    assert.ok(buildArgs(requests[1]).includes('--large-designs'));
  });
  it('never publishes or starts full work after a newer save cancels fast work', async () => {
    const controller = new AbortController(); let runs = 0; let published = false;
    await assert.rejects(refreshEdited(base, '/p/child.sv', 'child', async () => {
      runs++; controller.abort(); return result('obsolete');
    }, () => { published = true; }, controller.signal), /cancelled/);
    assert.equal(runs, 1); assert.equal(published, false);
  });
  it('allows full generation after a located fast failure', async () => {
    let runs = 0;
    const full = await refreshEdited(base, '/p/child.sv', 'child', async () => ++runs === 1 ?
      { status: 'error', message: 'child.sv:12: syntax error' } : result('top.md'),
    () => undefined, new AbortController().signal);
    assert.equal(full.primary, 'top.md'); assert.equal(runs, 2);
  });
});
