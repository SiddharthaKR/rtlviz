"""Conservative significant-bit bounds for combinational arithmetic in IR.

Repeated wire bits are correlated, so pre-extension does not create value bits.
Operator bounds refine an output only when the mathematical result fits it;
already wrapped outputs retain their representable envelope. X/Z operands have
no integer range and cannot establish that significant bits were dropped.
"""
from collections import defaultdict

from .regs import integer


def required_width(bounds, signed):
    low, high = bounds
    if not signed and low >= 0:
        return max(1, high.bit_length())
    width = 1
    while low < -(1 << (width - 1)) or high >= 1 << (width - 1):
        width += 1
    return width


class ArithmeticRanges:
    def __init__(self, cells):
        self.cells = cells
        self.drivers = defaultdict(set)
        for name, cell in cells.items():
            for pin, direction in cell['directions'].items():
                if direction == 'output':
                    for bit in cell['connections'].get(pin, []):
                        if not isinstance(bit, str):
                            self.drivers[bit].add(name)

    def value(self, bits, signed, seen=frozenset()):
        if not bits or any(isinstance(bit, str) and bit not in {'0', '1'} for bit in bits):
            return None
        coefficients = defaultdict(int)
        offset = 0
        for position, bit in enumerate(bits):
            weight = -(1 << position) if signed and position == len(bits) - 1 else 1 << position
            if isinstance(bit, str):
                offset += int(bit) * weight
            else:
                coefficients[bit] += weight
        envelope = (offset + sum(min(0, w) for w in coefficients.values()),
                    offset + sum(max(0, w) for w in coefficients.values()))
        variable = list(coefficients)
        common = set.intersection(*(self.drivers[b] for b in variable)) if variable else set()
        if len(common) != 1 or len(seen) >= 64:
            return envelope
        name = next(iter(common))
        if name in seen:
            return envelope
        cell = self.cells[name]
        if not any(cell['connections'].get(pin) == list(bits) for pin, direction in cell['directions'].items() if direction == 'output'):
            return envelope
        bounds = self.operation(cell, seen | {name})
        if bounds is None and cell['type'] in {'$add', '$sub', '$mul', '$neg'}:
            return None
        if bounds is not None and envelope[0] <= bounds[0] <= bounds[1] <= envelope[1]:
            return bounds
        return envelope

    def operation(self, cell, seen=frozenset()):
        cc, params, kind = cell['connections'], cell['parameters'], cell['type']
        if kind not in {'$add', '$sub', '$mul', '$neg'}:
            return None
        signed = bool(integer(params.get('A_SIGNED')) and
                      (kind == '$neg' or integer(params.get('B_SIGNED'))))
        a = self.value(cc.get('A', []), signed, seen)
        if a is None:
            return None
        if kind == '$neg':
            return -a[1], -a[0]
        b = self.value(cc.get('B', []), signed, seen)
        if b is None:
            return None
        if kind == '$add':
            return a[0] + b[0], a[1] + b[1]
        if kind == '$sub':
            if cc.get('A') == cc.get('B'):
                return 0, 0
            return a[0] - b[1], a[1] - b[0]
        if cc.get('A') == cc.get('B'):
            return (0 if a[0] <= 0 <= a[1] else min(a[0] ** 2, a[1] ** 2)), max(a[0] ** 2, a[1] ** 2)
        products = [x * y for x in a for y in b]
        return min(products), max(products)
