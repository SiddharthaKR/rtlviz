"""Normalize collected and split memory facts at the loader boundary."""
from .regs import integer


def load_memories(cells, declarations):
    memories = {}
    for name, decl in declarations.items():
        memories[name] = dict(id=name, width=decl['width'], depth=decl['size'],
                              ports=[], init={}, src=None)
    for name, cell in cells.items():
        kind, p, c = cell['type'], cell['parameters'], cell['connections']
        if not kind.startswith(('$memrd', '$memwr', '$meminit')) and kind not in {'$mem', '$mem_v2'}:
            continue
        identity = str(p.get('MEMID', name)).strip('"').lstrip('\\')
        if 'WIDTH' not in p or ('ABITS' not in p and not kind.startswith('$meminit')):
            raise ValueError(f'{name}: memory width/address metadata unavailable')
        width = integer(p.get('WIDTH'))
        memory = memories.setdefault(identity, dict(id=identity, width=width,
                    depth=integer(p['SIZE']) if 'SIZE' in p else None, ports=[], init={}, src=cell['src']))
        if memory['src'] is None:
            memory['src'] = cell['src']
        if 'INIT' in p:
            memory['init'][name] = p['INIT']
        if kind.startswith('$meminit'):
            memory['init'][name] = dict(parameters=p, connections=c, src=cell['src'])
            continue
        collected = kind in {'$mem', '$mem_v2'}
        for mode, prefix in [('read', 'RD_'), ('write', 'WR_')]:
            if not collected and not kind.startswith('$memrd' if mode == 'read' else '$memwr'):
                continue
            count = integer(p.get(prefix + 'PORTS'), 0) if collected else 1
            aw = integer(p.get('ABITS'), 0)
            for index in range(count):
                pre = prefix if collected else ''
                def bits(pin, size):
                    return c.get(pre + pin, [])[index * size:(index + 1) * size]
                def flag(key, default=None):
                    value = p.get(pre + key)
                    return ((integer(value) >> index) & 1) if value is not None else default
                clocked = flag('CLK_ENABLE')
                polarity = flag('CLK_POLARITY')
                memory['ports'].append(dict(id=f'{name}:{mode}:{index}', cell=name,
                    kind=mode, clock_bits=bits('CLK', 1),
                    edge=('pos' if polarity else 'neg') if polarity is not None else None,
                    enable_bits=bits('EN', 1 if mode == 'read' else width),
                    **{'async': not bool(clocked) if clocked is not None else None},
                    address_bits=bits('ADDR', aw), data_bits=bits('DATA', width),
                    transparency={k: v for k, v in p.items() if 'TRANSPARENCY' in k or 'TRANSPARENT' in k},
                    collision={k: v for k, v in p.items() if 'COLLISION' in k},
                    reset_init={**{k: v for k, v in p.items() if any(s in k for s in ('RESET', 'INIT', 'SRST', 'ARST'))},
                                'connections': {pin: bits(pin, 1) for pin in ('ARST', 'SRST') if pre + pin in c}},
                    parameters=dict(p), src=cell['src']))
        # Split forms carry no SIZE. A declaration, when present, is authoritative;
        # never substitute 2**ABITS for a missing physical memory depth.
    return [memories[k] for k in sorted(memories)]
