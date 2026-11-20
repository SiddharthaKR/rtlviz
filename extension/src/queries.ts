import type { QueryOptions } from './backend';

/** Identifier selection only; connectivity and ports always come from Python. */
export function selectedSignal(text: string): string {
  const name = text.trim();
  if (!/^(?:\\\S+|[A-Za-z_$][\w$]*(?:\.[A-Za-z_$][\w$]*)*)$/.test(name)) {
    throw new Error('Select one signal name (instance-qualified names are supported).');
  }
  return name;
}

export async function tracePorts(ports: string[],
  pick: (ports: string[], title: string) => Promise<string | undefined>): Promise<QueryOptions | undefined> {
  const source = await pick(ports, 'Trace path: from port');
  if (source === undefined) { return undefined; }
  const target = await pick(ports, 'Trace path: to port');
  return target === undefined ? undefined : { kind: 'path', source, target };
}
