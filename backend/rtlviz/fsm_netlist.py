"""Small, conservative interpreter for FSM control cones in worker JSON.

This is not a path-condition enumerator. Unknown cells/values stay unknown.
Register boundaries are never crossed while describing a control expression.
"""

from __future__ import annotations


def integer(value):
    if isinstance(value, int):
        return value
    return int(value, 2) if value and set(value) <= {'0', '1'} else None


class ControlNetlist:
    def __init__(self, module):
        self.module = module
        self.cells = module.get('cells', {})
        self.drivers = {}
        self.leaves = {}
        self.registers = {}
        self.names = {}
        for name, net in sorted(module.get('netnames', {}).items(),
                                key=lambda item: (item[0].startswith('$'), len(item[0]), item[0])):
            self.names.setdefault(tuple(net['bits']), name)
        for name, port in module.get('ports', {}).items():
            if port['direction'] == 'input':
                self.leaves[tuple(port['bits'])] = name
        for name, cell in self.cells.items():
            connections = cell.get('connections', {})
            kind = cell['type']
            if kind.startswith(('$dff', '$adff', '$sdff')):
                bits = tuple(connections['Q'])
                qname = self.names.get(bits, name)
                self.leaves[bits] = qname
                self.registers[qname] = cell
            for port, bits in connections.items():
                if cell.get('port_directions', {}).get(port) == 'output':
                    for offset, bit in enumerate(bits):
                        if isinstance(bit, int):
                            self.drivers[bit] = (name, port, offset)
        self.leaf_bits = {bit: (name, offset) for bits, name in self.leaves.items()
                          for offset, bit in enumerate(bits) if isinstance(bit, int)}

    def dependencies(self, bits, seen=None, *, env=None):
        seen = set() if seen is None else seen
        result = set()
        for bit in bits:
            if env is not None and self.value([bit], env) is not None:
                continue
            if bit in self.leaf_bits:
                result.add(self.leaf_bits[bit][0])
            elif isinstance(bit, int) and bit not in seen:
                seen.add(bit)
                driver = self.drivers.get(bit)
                if driver:
                    cell = self.cells[driver[0]]
                    if env is not None and cell['type'] in ('$mux', '$pmux'):
                        c = cell['connections']
                        select = self.value(c['S'], env)
                        if select is not None and (select == 0 or cell['type'] == '$mux' or select.bit_count() == 1):
                            if select == 0:
                                chosen = c['A']
                            elif cell['type'] == '$mux':
                                chosen = c['B']
                            else:
                                width = len(c['Y'])
                                offset = (select.bit_length() - 1) * width
                                chosen = c['B'][offset:offset+width]
                            result |= self.dependencies(chosen, seen, env=env)
                            continue
                    for port, values in cell['connections'].items():
                        if cell.get('port_directions', {}).get(port) == 'input':
                            result |= self.dependencies(values, seen, env=env)
        return result

    def describe(self, bits, seen=None):
        key = tuple(bits)
        if key in self.leaves:
            return self.leaves[key]
        if len(bits) == 1 and bits[0] in self.leaf_bits:
            name, offset = self.leaf_bits[bits[0]]
            return f'{name}[{offset}]'
        if all(bit in ('0', '1') for bit in bits):
            return str(int(''.join(reversed(bits)), 2)) if bits else '0'
        for leaf, name in self.leaves.items():
            if len(bits) > len(leaf) and tuple(bits[:len(leaf)]) == leaf and all(
                    bit == '0' for bit in bits[len(leaf):]):
                return f'zext({name}, {len(bits)})'
        seen = set() if seen is None else seen
        drivers = {self.drivers.get(bit, (None, None, None))[:2] for bit in bits}
        if len(drivers) == 1:
            name, port = next(iter(drivers))
            if name is not None and name not in seen:
                cell = self.cells[name]
                c = cell['connections']
                seen = seen | {name}
                arg = lambda p: self.describe(c.get(p, []), seen)
                def selected(text):
                    positions = [self.drivers[bit][2] for bit in bits]
                    if bits == c[port]:
                        return text
                    if len(positions) == 1:
                        return f'({text})[{positions[0]}]'
                    return f'({text})[{positions[-1]}:{positions[0]}]'
                symbols = {'$eq': '==', '$ne': '!=', '$lt': '<', '$le': '<=',
                           '$gt': '>', '$ge': '>=', '$add': '+', '$sub': '-',
                           '$logic_and': '&&', '$logic_or': '||', '$and': '&', '$or': '|'}
                if cell['type'] in symbols:
                    return selected(f'({arg("A")} {symbols[cell["type"]]} {arg("B")})')
                if cell['type'] in ('$logic_not', '$not', '$reduce_bool'):
                    if cell['type'] == '$logic_not':
                        return selected(f'({arg("A")} == 0)')
                    return selected(f'{"bool" if cell["type"] == "$reduce_bool" else "~"}({arg("A")})')
                if cell['type'] in ('$reduce_and', '$reduce_or'):
                    return selected(f'{"all" if cell["type"] == "$reduce_and" else "any"}({arg("A")})')
                return f'derived logic ({cell["type"]})'
        named = self.names.get(key)
        if named and not named.startswith('$'):
            return named
        if len(bits) > 1:
            return 'concat(' + ', '.join(self.describe([bit], seen) for bit in reversed(bits)) + ')'
        return 'derived logic (source unavailable)'

    def value(self, bits, env, seen=None):
        seen = set() if seen is None else seen
        total = 0
        for index, bit in enumerate(bits):
            if bit in ('0', '1'):
                value = int(bit)
            elif bit in self.leaf_bits:
                name, offset = self.leaf_bits[bit]
                full = env.get(name)
                value = None if full is None else (full >> offset) & 1
            elif bit in self.drivers and bit not in seen:
                name, port, offset = self.drivers[bit]
                full = self.cell_value(self.cells[name], port, env, seen | {bit})
                value = None if full is None else (full >> offset) & 1
            else:
                value = None
            if value is None:
                return None
            total |= value << index
        return total

    def cell_value(self, cell, port, env, seen):
        c, kind = cell['connections'], cell['type']
        val = lambda p: self.value(c.get(p, []), env, seen)
        a, b = val('A'), val('B')
        if kind in ('$eq', '$ne'):
            # A packed comparison can be decided by one known unequal bit,
            # even when other bits (for example start in another state) vary.
            width = max(len(c['A']), len(c['B']))
            vectors = []
            for p in ('A', 'B'):
                values = [self.value([bit], env, seen) for bit in c[p]]
                signed = all(integer(cell.get('parameters', {}).get(key, '0'))
                             for key in ('A_SIGNED', 'B_SIGNED'))
                pad = values[-1] if signed and values else 0
                vectors.append(values + [pad] * (width - len(values)))
            pairs = list(zip(*vectors))
            if any(x is not None and y is not None and x != y for x, y in pairs):
                return int(kind == '$ne')
            if all(x is not None and y is not None for x, y in pairs):
                return int(kind == '$eq')
            return None
        if kind in ('$reduce_and', '$reduce_or', '$reduce_bool', '$logic_not'):
            values = [self.value([bit], env, seen) for bit in c['A']]
            if kind == '$reduce_and':
                return 0 if 0 in values else (1 if all(v == 1 for v in values) else None)
            result = 1 if 1 in values else (0 if all(v == 0 for v in values) else None)
            return (1 - result if kind == '$logic_not' else result) if result is not None else None
        if kind in ('$mux', '$pmux'):
            select = val('S')
            if kind == '$mux':
                return (a if select == 0 else b) if select is not None else (a if a == b else None)
            if select == 0:
                return a
            if select is not None and select.bit_count() == 1:
                width = len(c['Y'])
                index = select.bit_length() - 1
                return self.value(c['B'][index * width:(index + 1) * width], env, seen)
            return None
        if kind in ('$logic_not', '$reduce_bool', '$reduce_or'):
            return None if a is None else int((not a) if kind == '$logic_not' else bool(a))
        if kind == '$not':
            return None if a is None else (~a) & ((1 << len(c[port])) - 1)
        if kind == '$logic_and' and (a == 0 or b == 0):
            return 0
        if kind == '$logic_or' and (a is not None and a != 0 or b is not None and b != 0):
            return 1
        if a is None or b is None:
            return None
        if kind in ('$lt', '$le', '$gt', '$ge') and any(
                integer(cell.get('parameters', {}).get(p, '0')) for p in ('A_SIGNED', 'B_SIGNED')):
            return None  # Never reinterpret a signed comparison as unsigned.
        operations = {'$eq': lambda: int(a == b), '$ne': lambda: int(a != b),
                      '$lt': lambda: int(a < b), '$le': lambda: int(a <= b),
                      '$gt': lambda: int(a > b), '$ge': lambda: int(a >= b),
                      '$add': lambda: a + b, '$sub': lambda: a - b,
                      '$and': lambda: a & b, '$or': lambda: a | b, '$xor': lambda: a ^ b,
                      '$logic_and': lambda: int(bool(a) and bool(b)),
                      '$logic_or': lambda: int(bool(a) or bool(b))}
        return operations[kind]() & ((1 << len(c[port])) - 1) if kind in operations else None

    def next_value(self, name, env):
        cell = self.registers[name]
        c, p = cell['connections'], cell.get('parameters', {})
        val = lambda port: self.value(c[port], env)
        # All inference is under explicitly deasserted reset. Unknown reset
        # controls are not silently treated as inactive.
        for port in ('ARST', 'SRST'):
            if port in c:
                active = val(port)
                polarity = integer(p.get(port + '_POLARITY', '1'))
                if active is None:
                    return None
                if active == polarity:
                    return integer(p.get(port + '_VALUE', ''))
        if 'EN' in c:
            enable = val('EN')
            if enable is None:
                return None
            if enable != integer(p.get('EN_POLARITY', '1')):
                return env.get(name)
        return val('D')

    def load_signal(self, name, env):
        """Resolve only selected mux branches to a direct input/register load."""
        bits = self.registers[name]['connections']['D']
        seen = set()
        while tuple(bits) not in self.leaves:
            drivers = {self.drivers.get(bit, (None, None, None))[:2] for bit in bits}
            if len(drivers) != 1:
                return None
            driver, _ = next(iter(drivers))
            if driver is None or driver in seen:
                return None
            seen.add(driver)
            cell = self.cells[driver]
            c = cell['connections']
            select = self.value(c.get('S', []), env)
            if select is None:
                return None
            if cell['type'] == '$mux':
                bits = c['B'] if select else c['A']
            elif cell['type'] == '$pmux':
                if select == 0:
                    bits = c['A']
                elif select.bit_count() == 1:
                    width = len(c['Y'])
                    offset = (select.bit_length() - 1) * width
                    bits = c['B'][offset:offset+width]
                else:
                    return None
            else:
                return None
        signal = self.leaves[tuple(bits)]
        return signal if signal != name else None

    def zero_tests_only(self, bits, register, seen=None):
        """Prove dependence on a counter is solely through zero/nonzero tests."""
        if register not in self.dependencies(bits):
            return True
        seen = set() if seen is None else seen
        drivers = {self.drivers.get(bit, (None, None, None))[:2] for bit in bits}
        if len(drivers) != 1:
            return False
        name, _ = next(iter(drivers))
        if name is None or name in seen or any(bit in self.leaf_bits for bit in bits):
            return False
        cell = self.cells[name]
        c = cell['connections']
        q = self.registers[register]['connections']['Q']
        if cell['type'] in ('$logic_not', '$reduce_bool', '$reduce_or') and c['A'] == q:
            return True
        if cell['type'] in ('$eq', '$ne'):
            for a, b in (('A', 'B'), ('B', 'A')):
                if c[a] == q and self.value(c[b], {}) == 0:
                    return True
            return False
        if cell['type'] not in ('$logic_and', '$logic_or', '$and', '$or', '$not', '$logic_not', '$mux'):
            return False
        return all(self.zero_tests_only(values, register, seen | {name})
                   for port, values in c.items() if cell.get('port_directions', {}).get(port) == 'input')

    def decrements_to_zero(self, register, env):
        """Prove the selected positive-counter update is exactly counter - 1.

        Mux selectors may depend on state/known inputs or counter zero tests;
        sampling counter values alone is not a proof for a symbolic load.
        """
        bits = self.registers[register]['connections']['D']
        q = self.registers[register]['connections']['Q']
        local = {**env, register: 1}
        seen = set()
        while True:
            drivers = {self.drivers.get(bit, (None, None, None))[:2] for bit in bits}
            if len(drivers) != 1:
                return False
            name, _ = next(iter(drivers))
            if name is None or name in seen:
                return False
            seen.add(name)
            cell = self.cells[name]
            c = cell['connections']
            if cell['type'] == '$sub':
                return (bits == c['Y'][:len(q)] and c['A'][:len(q)] == q
                        and all(bit == '0' for bit in c['A'][len(q):])
                        and self.value(c['B'], local) == 1)
            if cell['type'] not in ('$mux', '$pmux') or not self.zero_tests_only(c['S'], register):
                return False
            select = self.value(c['S'], local)
            if select is None:
                return False
            if select == 0:
                bits = c['A']
            elif cell['type'] == '$mux':
                bits = c['B']
            elif select.bit_count() == 1:
                width = len(c['Y'])
                offset = (select.bit_length() - 1) * width
                bits = c['B'][offset:offset+width]
            else:
                return False

    def arithmetic_update(self, name):
        """Require an actual feedback add/sub cell, not just changing samples."""
        cell = self.registers[name]
        pending = list(cell['connections']['D'])
        seen = set()
        while pending:
            bit = pending.pop()
            if bit in seen or bit in self.leaf_bits:
                continue
            seen.add(bit)
            if bit not in self.drivers:
                continue
            driver = self.cells[self.drivers[bit][0]]
            if driver['type'] in ('$add', '$sub'):
                if name in self.dependencies(driver['connections'].get('A', [])):
                    return True
            for port, bits in driver['connections'].items():
                if driver.get('port_directions', {}).get(port) == 'input':
                    pending.extend(bits)
        return False

    def reset_environment(self):
        env = {}
        for cell in self.registers.values():
            for port in ('ARST', 'SRST'):
                if port in cell['connections']:
                    bits = cell['connections'][port]
                    if tuple(bits) in self.leaves:
                        env[self.leaves[tuple(bits)]] = 1 - integer(cell.get('parameters', {}).get(port + '_POLARITY', '1'))
        return env
