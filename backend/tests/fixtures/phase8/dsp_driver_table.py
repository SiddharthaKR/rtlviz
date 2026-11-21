"""Self-contained AST fixture reproducing the supplied PyRPL address table."""
from collections import OrderedDict

raise RuntimeError('Driver code must never execute')

DSP_INPUTS = OrderedDict([
    ('in1', 10),  # routing codes share this table with the DSP slaves
    ('in2', 11), ('out1', 12), ('out2', 13),
    ('iq0', 5), ('iq1', 6), ('iq2', 7), ('iq2_2', 14),
    ('pid0', 0), ('pid1', 1), ('pid2', 2),
    ('asg0', 8), ('asg1', 9), ('trig', 3), ('iir', 4),
    # Comments must not affect the AST literal table.
    ('off', 15),
])


def dsp_addr_base(name):
    number = DSP_INPUTS[name]
    return 0x40300000 + number * 0x10000


class DspModule:
    def __init__(self, parent, name):
        self._number = DSP_INPUTS[name]
        self.addr_base = dsp_addr_base(name)


class Pid(DspModule):
    set_sp = IntRegister(address=0x104, bits=14)
