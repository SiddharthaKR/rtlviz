"""Yosys JSON to the version-one inventory IR. No RTL parsing."""

import json
from pathlib import Path
import re

from .frontend import Elaboration, digest
from .ir import Design, Instance, Module, Port, Source, reachable_module_keys
from .regs import display_parameter, extract_registers, integer


def parse_source(value):
    if not value:
        return None
    # Yosys combines locations with '|'; use the first actual location.
    for part in str(value).split('|'):
        match = re.match(r'^(.*):(\d+)(?:\.(\d+))?(?:-.*)?$', part.strip())
        if match:
            return Source(str(Path(match[1]).resolve()), int(match[2]),
                          int(match[3]) if match[3] else None)
    return None


def base_name(name, attributes, frontend=None):
    if attributes.get('hdlname'):
        return attributes['hdlname'].split()[0]
    if name.startswith('$paramod'):
        parts = name.split('\\')
        if len(parts) > 1:
            return parts[1]
    if frontend == 'slang':
        # read_slang names elaborated copies <declaration>$<instance.path>.
        # This identifies the declaration only; analysis must separately prove
        # equal parameters and bodies before sharing any facts.
        match = re.match(r'^(.+)\$[^$]+\.[^$]+$', name)
        if match:
            return match[1]
    return name


def load_modules(raw, *, frontend, revision, requested_frontend=None):
    modules = {}
    for key, spec in raw.items():
        attributes = spec.get('attributes', {})
        module = Module(key, base_name(key, attributes, frontend),
                        src=parse_source(attributes.get('src')),
                        blackbox=bool(integer(attributes.get('blackbox'))),
                        frontend=frontend, based_on_revision=revision,
                        requested_frontend=requested_frontend or frontend,
                        current_revision=revision)
        module.parameters = {k: display_parameter(v) for k, v in
                             spec.get('parameter_default_values', {}).items()}
        if 'parameter_default_values' not in spec:
            module.parameter_source = 'unavailable'
        port_specs = {} if attributes.get('rtlviz_unknown_interface') else spec.get('ports', {})
        for name, port in port_specs.items():
            net = spec.get('netnames', {}).get(name, {})
            bits = port['bits']
            offset = port.get('offset', net.get('offset', 0))
            left, right = offset + len(bits) - 1, offset
            if port.get('upto', net.get('upto')):
                left, right = right, left
            signed = port.get('signed', net.get('signed'))
            signed_source = 'netlist' if signed is not None else None
            # Stock write_json omits is_signed when false. This contract applies
            # to read_verilog, not to slang's separately emitted provenance.
            if (signed is None and frontend == 'verilog' and
                    attributes.get('rtlviz_unmodeled_via') != 'split'):
                signed, signed_source = 0, 'read_verilog write_json default'
            module.ports.append(Port(name, port['direction'], len(bits),
                                     bool(integer(signed)) if signed is not None else None,
                                     parse_source(port.get('attributes', {}).get('src') or
                                                  net.get('attributes', {}).get('src')),
                                     list(bits), left, right,
                                     signed_source))
        module.registers, module.warnings = extract_registers(spec, parse_source)
        if attributes.get('rtlviz_unknown_interface'):
            module.parameter_source = 'unavailable'
            module.warnings.append('Missing module: port widths and directions unknown; no interface declarations available')
        from .memory import load_memories
        module.nets = {name: dict(bits=list(net['bits']),
                                 signed=bool(integer(net['signed'])) if 'signed' in net else None,
                                 offset=net.get('offset', 0), upto=net.get('upto', 0),
                                 src=parse_source(net.get('attributes', {}).get('src')))
                       for name, net in spec.get('netnames', {}).items()}
        module.cells = {name: dict(type=cell['type'],
                                  parameters=dict(cell.get('parameters', {})),
                                  connections={p: list(b) for p, b in cell.get('connections', {}).items()},
                                  directions=dict(cell.get('port_directions', {})),
                                  src=parse_source(cell.get('attributes', {}).get('src')))
                        for name, cell in sorted(spec.get('cells', {}).items())}
        module.memories = load_memories(module.cells, spec.get('memories', {}))
        module.connectivity_available = True
        for name, cell in sorted(spec.get('cells', {}).items()):
            target = cell['type']
            if target not in raw:
                continue  # Internal operators are not hierarchy instances.
            attrs = cell.get('attributes', {})
            target_attrs = raw[target].get('attributes', {})
            blackbox = bool(integer(target_attrs.get('blackbox')))
            reason = attrs.get('rtlviz_reason') or target_attrs.get('rtlviz_reason')
            module.instances.append(Instance(name, target,
                {k: display_parameter(v) for k, v in cell.get('parameters', {}).items()},
                cell.get('connections', {}), parse_source(attrs.get('src')), blackbox,
                reason or ('blackbox interface; implementation unavailable' if blackbox else None)))
        locations = [attributes.get('src')]
        locations += [item.get('attributes', {}).get('src')
                      for group in ('netnames', 'cells', 'ports')
                      for item in spec.get(group, {}).values()]
        module.elaboration_inputs = sorted({source.file for location in locations if location
                                           for part in location.split('|')
                                           if (source := parse_source(part)) is not None})
        modules[key] = module
    return modules


def apply_parameter_provenance(modules, netlist, revision):
    metadata_path = netlist.with_suffix('.metadata.json')
    if not metadata_path.exists():
        return
    metadata = json.loads(metadata_path.read_text())
    if metadata.get('revision') != revision:
        return
    for key, record in metadata.get('module_parameters', {}).items():
        if key not in modules:
            continue
        module = modules[key]
        # A string x/z has no wire identity. Supplement named-read disclosure
        # only with an exact declaration identity from the same elaboration.
        # This metadata establishes a source read, never a consumer connection.
        reads = {(r['name'], str(Path(r['src']['file']).resolve()), r['src']['line'], r['src']['col'])
                 for r in record.get('read_declarations', [])}
        for name, net in module.nets.items():
            src = net.get('src')
            if src and (name.rsplit('.', 1)[-1], src.file, src.line, src.col) in reads:
                net['source_read'] = True
                net['source_read_provenance'] = 'pyslang elaborated declaration identity'
        if module.parameter_source == 'unavailable':
            module.parameters = dict(record['values'])
            module.parameter_source = record['source']
        for port in module.ports:
            facts = record.get('ports', {}).get(port.name, {})
            if port.signed is None and isinstance(facts.get('signed'), bool):
                port.signed = facts['signed']
                port.signed_source = record['source']


def load_design(result: Elaboration, *, top: str, scope: str = 'full') -> Design:
    if scope not in {'full', 'standalone'}:
        raise ValueError('v1 supports full or standalone inventory only')
    raw = json.loads(result.netlist.read_text())['modules']
    modules = load_modules(raw, frontend=result.frontend, revision=result.revision,
                           requested_frontend=result.requested_frontend)
    apply_parameter_provenance(modules, result.netlist, result.revision)
    records = []
    for record in result.split_results:
        record = dict(record)
        child_raw = json.loads(Path(record['netlist']).read_text())['modules']
        children = load_modules(child_raw, frontend=record['frontend'], revision=record['revision'])
        apply_parameter_provenance(children, Path(record['netlist']), record['revision'])
        prefix = '$split$' + digest([record['module'], record['parameters']])[:20] + '\\'
        keys = {key: prefix + key for key in children}
        for key, child in children.items():
            child.name = keys[key]
            child.parent_type = record['parent_type']
            for instance in child.instances:
                instance.module = keys[instance.module]
            modules[child.name] = child
        record['child_key'] = keys[record['module']]
        # Generated signatures must link back to original declarations, never
        # temporary stub lines. Use separately elaborated original-source facts.
        original = children[record['module']]
        for signature_key in (record['parent_type'], record['module']):
            if signature_key not in modules:
                continue
            signature = modules[signature_key]
            signature.src = original.src
            originals = {p.name: p for p in original.ports}
            for port in signature.ports:
                child_port = originals.get(port.name)
                port.src = child_port.src if child_port else None
                if child_port and port.signed is None:
                    port.signed, port.signed_source = child_port.signed, child_port.signed_source
        records.append(record)
    if top not in modules:
        raise ValueError(f'Top module {top} absent from elaborated design')
    for module in modules.values():
        module.ports.sort(key=lambda p: (p.src is None, p.src.file if p.src else '',
                                         p.src.line if p.src else 0,
                                         (p.src.col or 0) if p.src else 0))
        locations = [module.src] + [p.src for p in module.ports] + [r.src for r in module.registers]
        locations += [i.src for i in module.instances]
        module.elaboration_inputs = sorted(set(module.elaboration_inputs) |
                                           {src.file for src in locations if src})
        # Temporary generated interface locations are not original RTL. Split
        # signatures have already been restored above. Other generated library
        # sources must explicitly remain unavailable rather than linking to
        # a deleted temporary file with misleading declaration line numbers.
        for item in [module, *module.ports, *module.registers, *module.instances]:
            if (item.src and re.search(r'/rtlviz-[^/]+/library-\d+\.sv$', item.src.file.replace('\\', '/'))):
                module.warnings.append('Generated library interface source unavailable; original declaration location not retained')
                item.src = None
    design = Design(top, modules, result.revision, result.revision, result.frontend,
                    result.requested_frontend, list(result.warnings), scope=scope,
                    split_results=records, fallback_reason=result.fallback_reason)
    reached = reachable_module_keys(design.to_dict())
    for key, module in modules.items():
        module.reachable = key in reached
    return design
