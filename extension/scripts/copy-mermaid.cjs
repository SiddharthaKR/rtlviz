// No network, CDN or runtime dependency on another Markdown extension.
const fs = require('node:fs');
const path = require('node:path');
const root = path.resolve(__dirname, '..');
// Direct devDependency installed by npm; do not depend on package export maps.
const source = path.join(root, 'node_modules', 'mermaid');
fs.mkdirSync(path.join(root, 'media'), { recursive: true });
fs.copyFileSync(path.join(source, 'dist', 'mermaid.min.js'), path.join(root, 'media', 'mermaid.min.js'));
fs.copyFileSync(path.join(source, 'LICENSE'), path.join(root, 'media', 'mermaid.LICENSE'));
