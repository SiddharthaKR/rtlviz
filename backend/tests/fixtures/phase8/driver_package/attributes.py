class IntRegister:
    def __init__(self, address, bits=32, shift=0):
        raise RuntimeError('Never execute descriptors')


class FloatRegister(IntRegister):
    pass


class GainRegister(IntRegister):
    pass


class FilterRegister(IntRegister):
    pass


class SelectRegister(IntRegister):
    pass


class PWMRegister(IntRegister):
    pass
