import type { Warning } from './backend';

/** Source mapping only. Python owns all analysis and assumption disclosures. */
export function diagnosticItems(values: (Warning | string)[]): {
  file: string; line: number; message: string; severity: string; code?: string
}[] {
  return values.flatMap(value => {
    if (typeof value === 'string' || typeof value.file !== 'string' ||
        typeof value.line !== 'number' || !Number.isInteger(value.line) || value.line < 1) { return []; }
    const approximate = typeof value.location === 'string' && value.location.startsWith('approximate (') ?
      ` [location: ${value.location}]` : '';
    return [{ file: value.file, line: value.line - 1,
      message: (value.msg ?? value.message ?? value.code ?? 'rtlviz warning') + approximate,
      severity: value.severity ?? 'warning', code: value.code ?? value.kind }];
  });
}
