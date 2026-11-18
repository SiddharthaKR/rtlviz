import { strict as assert } from 'node:assert';
import { pathToFileURL } from 'node:url';
import * as path from 'node:path';
import { extendMarkdownIt, previews } from '../src/preview';

describe('Markdown presentation overlay', () => {
  const page = path.resolve('output/module.md');
  const env = { currentDocument: pathToFileURL(page).href };
  function markdown() {
    const md: Parameters<typeof extendMarkdownIt>[0] = { renderer: {
      rules: { fence: () => '<pre>ordinary code</pre>' },
      render: () => '<p>previous facts</p>', renderToken: (_tokens, index) => index === 0 ? '<a>' : '</a>'
    } };
    return extendMarkdownIt(md);
  }
  it('shows first use without a previous revision and retains old facts during reruns', () => {
    const md = markdown();
    previews.set(page, { basedOn: null, changedFiles: [] });
    assert.match(md.renderer.render([], {}, env), /Analysis in progress/);
    previews.set(page, { basedOn: 'abcdef1234567890', changedFiles: ['rtl/a.sv'], publishedAt: Date.now() - 2000 });
    const html = md.renderer.render([], {}, env);
    assert.match(html, /Stale: based on abcdef123456/);
    assert.match(html, /rtl\/a.sv/);
    assert.match(html, /previous facts/);
    previews.delete(page);
    assert.equal(md.renderer.render([], {}, env), '<p>previous facts</p>');
  });
  it('escapes errors and adds the old-line warning to changed source links', () => {
    const md = markdown();
    previews.set(page, { basedOn: 'old', changedFiles: [path.resolve('rtl/a.sv')], error: '<error>' });
    assert.match(md.renderer.render([], {}, env), /&lt;error&gt;/);
    const tokens = [{ info: '', content: '', attrGet: () => '../rtl/a.sv#L3' },
      { info: '', content: '', attrGet: () => null }];
    md.renderer.rules.link_open!(tokens, 0, {}, env, md.renderer);
    assert.match(md.renderer.rules.link_close!(tokens, 1, {}, env, md.renderer), /line refs from old; file changed/);
    previews.delete(page);
  });
  it('renders Mermaid fences as escaped local-script targets and preserves other fences', () => {
    const md = markdown();
    const tokens = [{ info: 'mermaid', content: 'graph LR; A[<script>]', attrGet: () => null }];
    assert.match(md.renderer.rules.fence!(tokens, 0, {}, env, md.renderer), /class="mermaid"/);
    assert.match(md.renderer.rules.fence!(tokens, 0, {}, env, md.renderer), /&lt;script&gt;/);
    tokens[0].info = 'verilog';
    assert.equal(md.renderer.rules.fence!(tokens, 0, {}, env, md.renderer), '<pre>ordinary code</pre>');
  });
});
