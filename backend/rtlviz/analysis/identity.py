"""Conservative identity proof for frontend-specialized module copies.

Equal port/net/cell identities and bit numbers are required. We deliberately
do not guess a correspondence between renamed cells or renumbered nets: that
may miss reuse, but cannot merge bodies whose equivalence is unproved.
"""
from hashlib import sha256
import json

from ..graph import record


def stable(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'))


class StructuralIdentity:
    def __init__(self, modules, revision):
        self.modules = modules
        self.revision = revision
        self.cache = {}
        self.active = set()
        self.invocations = {key: set() for key in modules}
        for module in modules.values():
            for instance in module['instances']:
                self.invocations[instance['module']].add(stable(instance['parameters']))

    def key(self, name):
        if name in self.cache:
            return self.cache[name]
        if name in self.active:
            raise ValueError('recursive hierarchy is unsupported: ' + name)
        self.active.add(name)
        try:
            module = self.modules[name]
            cells = {}
            for cell_name, cell in module.get('cells', {}).items():
                cell = dict(cell)
                if cell['type'] in self.modules:
                    cell['type'] = self.key(cell['type'])
                cells[cell_name] = cell
            instances = []
            for instance in module['instances']:
                instance = dict(instance)
                instance['module'] = self.key(instance['module'])
                instances.append(instance)
            proof = dict(ports=module['ports'], cells=cells, nets=module.get('nets', {}),
                         registers=module['registers'], instances=instances,
                         memories=module.get('memories', []), blackbox=module.get('blackbox'),
                         src=module.get('src'), connectivity_available=module.get('connectivity_available'))
            # Source provenance is retained too: sharing must not send source
            # links to a different declaration. Resolved parameters remain a
            # separate key component even if optimization erased their effect.
            fingerprint = sha256(stable(normalize(proof)).encode()).hexdigest()
            result = (module['base_name'], stable(module.get('parameters', {})),
                      module.get('parameter_source'), tuple(sorted(self.invocations[name])), fingerprint,
                      module.get('based_on_revision', self.revision), module.get('frontend'))
            self.cache[name] = result
            return result
        finally:
            self.active.remove(name)


def normalize(value):
    value = record(value)
    if isinstance(value, dict):
        return {k: normalize(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [normalize(v) for v in value]
    return value
