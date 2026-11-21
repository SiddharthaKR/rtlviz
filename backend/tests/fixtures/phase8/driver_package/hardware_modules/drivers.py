from collections import OrderedDict
from ..attributes import IntRegister, FloatRegister, GainRegister, FilterRegister, SelectRegister, PWMRegister

DSP_INPUTS = OrderedDict([('pid0', 0), ('pid1', 1), ('pid2', 2), ('trig', 3), ('iir', 4),
                          ('iq0', 5), ('iq1', 6), ('iq2', 7), ('asg0', 8), ('off', 15)])


def dsp_addr_base(name):
    number = DSP_INPUTS[name]
    return 0x40300000 + number*0x10000


class DspModule:
    def __init__(self, rp, name):
        self._number = DSP_INPUTS[name]
        self.addr_base = dsp_addr_base(name)

    input = SelectRegister(0)
    output_direct = SelectRegister(4)


class FilterModule(DspModule):
    inputfilter = FilterRegister(0x120)


class Pid(FilterModule):
    setpoint = FloatRegister(0x104, bits=14)
    p = GainRegister(0x108, bits=24, norm=runtime_norm())
    i = GainRegister(0x10C, bits=24, norm=runtime_norm())
    min_voltage = FloatRegister(0x124, bits=14)
    max_voltage = FloatRegister(0x128, bits=14)
    absent = IntRegister(0x3FC, bits=7)


class Iq(FilterModule):
    amplitude = GainRegister(0x114, bits=18, norm=runtime_norm())


class Trig(FilterModule):
    threshold = FloatRegister(0x118, bits=14)


class IIR(FilterModule):
    gain = GainRegister(0x100, bits=24)


class HK:
    addr_base = 0x40000000
    led = IntRegister(0x30)
    encoded = PWMRegister(0x34, bits=8)
    wrong_bits = IntRegister(0x38, bits=16)
