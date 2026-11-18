/** Placement only: semantic parsing/elaboration belongs to Python. */
export interface Declaration { name: string; line: number; character: number }

export function moduleDeclarations(text: string): Declaration[] {
  // Blank comments and strings without moving any offset or newline.
  const clean = text.replace(/\/\*[\s\S]*?\*\/|\/\/[^\r\n]*|"(?:\\[\s\S]|[^"\\])*"/g,
    match => match.replace(/[^\r\n]/g, ' '));
  const pattern = /\bmodule\s+(?:(?:automatic|static)\s+)?(\\[^\s]+|[A-Za-z_$][\w$]*)/g;
  const declarations: Declaration[] = [];
  for (const match of clean.matchAll(pattern)) {
    const before = clean.slice(0, match.index);
    declarations.push({ name: match[1], line: (before.match(/\n/g) ?? []).length,
      character: before.length - before.lastIndexOf('\n') - 1 });
  }
  return declarations;
}

export function moduleAtLine(text: string, line: number): Declaration | undefined {
  return moduleDeclarations(text).filter(module => module.line <= line).at(-1);
}
