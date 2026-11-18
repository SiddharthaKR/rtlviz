/** A display overlay only; never edits the backend's deterministic fact bodies. */
import { fileURLToPath } from 'node:url';
import * as path from 'node:path';

export interface PreviewState {
  basedOn: string | null;
  changedFiles: string[];
  publishedAt?: number;
  error?: string;
  waiting?: boolean;
}
export const previews = new Map<string, PreviewState>();
export const escapeHtml = (text: string): string => text.replace(/[&<>"']/g,
  c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]!));

interface Token { info: string; content: string; attrGet(name: string): string | null }
interface Environment { currentDocument?: string | { fsPath?: string; toString(): string } }
interface MarkdownIt {
  renderer: {
    rules: Record<string, ((tokens: Token[], index: number, options: unknown, env: Environment,
      renderer: unknown) => string) | undefined>;
    render(tokens: Token[], options: unknown, env: Environment): string;
    renderToken(tokens: Token[], index: number, options: unknown): string;
  };
}
function documentPath(env: Environment): string | undefined {
  const value = env?.currentDocument;
  if (!value) { return undefined; }
  if (typeof value !== 'string' && value.fsPath) { return value.fsPath; }
  try { return fileURLToPath(String(value)); } catch { return String(value); }
}

export function extendMarkdownIt(md: MarkdownIt): MarkdownIt {
  const fence = md.renderer.rules.fence;
  md.renderer.rules.fence = (tokens, index, options, env, renderer) => {
    if (tokens[index].info.trim().split(/\s+/)[0] === 'mermaid') {
      return `<pre class="mermaid">${escapeHtml(tokens[index].content)}</pre>\n`;
    }
    return fence ? fence(tokens, index, options, env, renderer) : '';
  };
  const render = md.renderer.render.bind(md.renderer);
  md.renderer.render = (tokens, options, env) => {
    const file = documentPath(env);
    const state = file ? previews.get(file) : undefined;
    const body = render(tokens, options, env);
    if (!state) { return body; }
    const age = state.publishedAt ? `${Math.max(0, Math.floor((Date.now() - state.publishedAt) / 1000))}s` : 'age unavailable';
    const message = state.error ? (state.basedOn ? 'Stale: elaboration failed; attempted revision unavailable.' : 'Analysis failed.') :
      state.basedOn ? `Stale: based on ${state.basedOn.slice(0, 12)} (${age}). ${state.waiting ? 'Regeneration required.' : 'Analyzing newer RTL...'}` :
      state.waiting ? 'Analysis required.' : 'Analysis in progress';
    const banner = `<aside role="status" style="border:2px solid var(--vscode-editorWarning-foreground);padding:12px;margin-bottom:16px"><strong>${escapeHtml(message)}</strong>` +
      `<p>based_on_revision: ${escapeHtml(state.basedOn ?? 'null')}; current_revision: pending backend analysis</p>` +
      `<p>Changed files: ${escapeHtml(state.changedFiles.join(', ') || 'none recorded')}</p>` +
      (state.error ? `<pre>${escapeHtml(state.error)}</pre>` : '') + '</aside>\n';
    return banner + body;
  };
  // Add old-line notes in the preview while the backend is still analyzing.
  const linkOpen = md.renderer.rules.link_open;
  const linkClose = md.renderer.rules.link_close;
  const notes: boolean[] = [];
  md.renderer.rules.link_open = (tokens, index, options, env, renderer) => {
    const file = documentPath(env);
    const state = file ? previews.get(file) : undefined;
    const href = tokens[index].attrGet('href');
    let changed = false;
    if (state?.basedOn && href && file) {
      try {
        const target = decodeURIComponent(href.split('#')[0]);
        const absolute = target.startsWith('file:') ? fileURLToPath(target) : path.resolve(path.dirname(file), target);
        changed = state.changedFiles.some(changedFile => path.resolve(changedFile) === absolute);
      } catch { /* Non-file link. */ }
    }
    notes.push(changed);
    return linkOpen ? linkOpen(tokens, index, options, env, renderer) : md.renderer.renderToken(tokens, index, options);
  };
  md.renderer.rules.link_close = (tokens, index, options, env, renderer) => {
    const file = documentPath(env);
    const state = file ? previews.get(file) : undefined;
    const note = notes.pop() && state?.basedOn ? ` (line refs from ${escapeHtml(state.basedOn)}; file changed)` : '';
    return (linkClose ? linkClose(tokens, index, options, env, renderer) : md.renderer.renderToken(tokens, index, options)) + note;
  };
  return md;
}
