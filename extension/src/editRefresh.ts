import type { CliResult, GenerateOptions } from './backend';

/** Transport sequence only. Python selects dependencies, scope and destinations. */
export async function refreshEdited(
  base: GenerateOptions, editedFile: string, module: string,
  run: (options: GenerateOptions, signal: AbortSignal) => Promise<CliResult>,
  publishFast: (result: CliResult) => void, signal: AbortSignal
): Promise<CliResult> {
  const fast = await run({ ...base, query: undefined, warnings: undefined,
    largeDesigns: true, editedFile, module, top: undefined }, signal);
  if (signal.aborted) { throw new Error('rtlviz edit refresh cancelled'); }
  publishFast(fast);
  // Fast errors still allow the full design to report located errors/staleness.
  const full = await run({ ...base, query: undefined, warnings: undefined,
    largeDesigns: true, editedFile: undefined, module: undefined, top: undefined, fullDesignRefresh: true }, signal);
  if (signal.aborted) { throw new Error('rtlviz edit refresh cancelled'); }
  return full;
}
