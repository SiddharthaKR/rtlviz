from . import hardware_modules as rp
from .pyrpl_utils import get_unique_name_list_from_class_list

raise RuntimeError('AST fixture must not execute')


class RedPitaya:
    cls_modules = [rp.HK] + [rp.Iq]*3 + [rp.Pid]*3 + [rp.Trig, rp.IIR]

    def makemodules(self):
        names = get_unique_name_list_from_class_list(self.cls_modules)
        for cls, name in zip(self.cls_modules, names):
            self.makemodule(name, cls)
