/* global mermaid */
(() => {
  let pending = Promise.resolve();
  function render() {
    pending = pending.then(async () => {
      if (typeof mermaid === 'undefined') { return; }
      mermaid.initialize({ startOnLoad: false, securityLevel: 'strict', theme: 'default' });
      const nodes = document.querySelectorAll('pre.mermaid:not([data-processed])');
      if (nodes.length) { await mermaid.run({ nodes }); }
    }).catch(error => console.error('rtlviz Mermaid preview:', error));
  }
  window.addEventListener('vscode.markdown.updateContent', render);
  if (document.readyState === 'loading') { document.addEventListener('DOMContentLoaded', render); }
  else { render(); }
})();
