"""Extract sequential inventory without inferring connectivity from RTL."""

from .ir import Register


def integer(value, default=0):
    if value is None:
        return default
    if isinstance(value, int):
        return value
    return int(value, 2)


def display_parameter(value):
    if isinstance(value, str) and value and set(value) <= set('01'):
        return str(int(value, 2))
    if isinstance(value, str) and value and set(value) <= set('01xz'):
        return f"{len(value)}'b{value}"
    return str(value)


class Names:
    """Resolve bits to existing net names, preserving slice direction and aliases."""

    def __init__(self, module):
        self.nets = module.get('netnames', {})
        # Declared source-grounded aliases win over auto names. Ports also name
        # real bits even when a frontend omits the corresponding netname entry.
        self.nets = {**module.get('ports', {}), **self.nets}
        self.ordered = sorted(self.nets, key=lambda n: (
            n.startswith('$'), not bool(self.nets[n].get('attributes', {}).get('src')), n))

    def index(self, spec, position):
        offset = spec.get('offset', 0)
        return offset + (len(spec['bits']) - 1 - position if spec.get('upto') else position)

    def text(self, bits):
        if not bits:
            return '{}'
        # Consume LSB-first runs, then reverse for Verilog concatenation order.
        pieces, start = [], 0
        while start < len(bits):
            best = None
            for name in self.ordered:
                spec = self.nets[name]
                for pos, bit in enumerate(spec['bits']):
                    if bit != bits[start] or isinstance(bit, str):
                        continue
                    length = 0
                    while (start + length < len(bits) and pos + length < len(spec['bits'])
                           and bits[start + length] == spec['bits'][pos + length]):
                        length += 1
                    rank = (not name.startswith('$'),
                            bool(spec.get('attributes', {}).get('src')), length)
                    if best is None or rank > best[0]:
                        best = (rank, length, name, spec, pos)
            if best:
                _, length, name, spec, pos = best
                if pos == 0 and length == len(spec['bits']):
                    piece = name
                else:
                    low, high = self.index(spec, pos), self.index(spec, pos + length - 1)
                    piece = f'{name}[{high}:{low}]' if length > 1 else f'{name}[{low}]'
            else:
                length = 1
                bit = bits[start]
                # Unknown unnamed bits are explicit netlist identities, never
                # fabricated RTL identifiers.
                piece = f"1'b{bit}" if isinstance(bit, str) else f'<unnamed bit {bit}>'
            pieces.append(piece)
            start += length
        return pieces[0] if len(pieces) == 1 else '{' + ', '.join(reversed(pieces)) + '}'


SUPPORTED = {'$dff', '$dffe', '$adff', '$adffe', '$sdff', '$sdffe', '$sdffce'}


def extract_registers(module, parse_source):
    names, result, warnings = Names(module), [], []
    for key, cell in sorted(module.get('cells', {}).items()):
        kind = cell['type']
        if kind not in SUPPORTED:
            if any(token in kind.lower() for token in ('dff', 'latch', '$ff', '$sr')):
                warnings.append(f'{key}: unrecognized sequential cell {kind}; inventory unavailable')
            continue
        connections, params = cell.get('connections', {}), cell.get('parameters', {})
        q = connections.get('Q', [])
        if not q:
            warnings.append(f'{key}: {kind} has no Q bits')
            continue
        reset = 'ARST' if kind.startswith('$ad') else 'SRST' if kind.startswith('$sd') else None
        enabled = kind.endswith('e')
        value = params.get(f'{reset}_VALUE') if reset else None
        if isinstance(value, str):
            value = f"{len(q)}'b{value}"
        clock_polarity = params.get('CLK_POLARITY')
        for parameter in ['CLK_POLARITY'] + ([f'{reset}_POLARITY', f'{reset}_VALUE'] if reset else []) + (['EN_POLARITY'] if enabled else []):
            if parameter not in params:
                warnings.append(f'{key}: missing {parameter}; inventory field unknown')
        for pin in ['CLK'] + ([reset] if reset else []) + (['EN'] if enabled else []):
            if not connections.get(pin):
                warnings.append(f'{key}: missing {pin} connection; inventory field unknown')
        result.append(Register(
            key, names.text(q), len(q), names.text(connections['CLK']) if connections.get('CLK') else None,
            ('pos' if integer(clock_polarity) else 'neg') if clock_polarity is not None else None,
            'async' if reset == 'ARST' else 'sync' if reset else 'none',
            names.text(connections[reset]) if reset and connections.get(reset) else None,
            value, integer(params[f'{reset}_POLARITY']) if reset and f'{reset}_POLARITY' in params else None,
            names.text(connections['EN']) if enabled and connections.get('EN') else None,
            integer(params['EN_POLARITY']) if enabled and 'EN_POLARITY' in params else None,
            parse_source(cell.get('attributes', {}).get('src')), list(q), enabled=enabled))
    return result, warnings
