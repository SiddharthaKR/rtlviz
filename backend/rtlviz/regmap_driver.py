"""Static PyRPL driver declarations. Never import or execute driver code."""
from __future__ import annotations

import ast
import hashlib
from pathlib import Path
import re


def symbol(node):
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    return None


def evaluate(node, env):
    reader = env.get('__rtlviz_static_reader__')
    if reader is not None:
        return reader.value(node, env)
    if isinstance(node, ast.Constant) and type(node.value) is int:
        return node.value
    if isinstance(node, ast.Name):
        return env.get(node.id)
    if isinstance(node, ast.Attribute):
        return env.get(symbol(node.value) + '.' + node.attr) if symbol(node.value) else None
    if isinstance(node, ast.UnaryOp):
        value = evaluate(node.operand, env)
        if value is not None:
            if isinstance(node.op, ast.USub):
                return -value
            if isinstance(node.op, ast.UAdd):
                return value
            if isinstance(node.op, ast.Invert):
                return ~value
    if isinstance(node, ast.BinOp):
        a, b = evaluate(node.left, env), evaluate(node.right, env)
        if a is None or b is None or abs(a) > 2**64 or abs(b) > 2**64:
            return None
        if isinstance(node.op, ast.Add):
            return a+b
        if isinstance(node.op, ast.Sub):
            return a-b
        if isinstance(node.op, ast.Mult):
            return a*b
        if isinstance(node.op, ast.LShift) and 0 <= b <= 64:
            return a << b
        if isinstance(node.op, ast.RShift) and 0 <= b <= 64:
            return a >> b
        if isinstance(node.op, ast.BitOr):
            return a | b
        if isinstance(node.op, ast.BitAnd):
            return a & b
    return None


def assignments(body):
    for node in body:
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    yield target.id, node.value, node.lineno
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.value:
            yield node.target.id, node.value, node.lineno


def constructor_schemas(directory, paths, manifest, disclosures):
    """Read constructor signatures/defaults when PyRPL ships them nearby.

    These files are semantic inputs too. No default width is manufactured when
    a custom descriptor or an unavailable superclass hides its signature.
    """
    definitions = {}
    sources = list(paths)
    for name in ('attributes.py', 'modules.py'):
        path = directory.parent / name
        if path.is_file() and path not in sources:
            sources.append(path)
    for path in sources:
        data = path.read_bytes()
        manifest[str(path.resolve())] = hashlib.sha256(data).hexdigest()
        try:
            tree = ast.parse(data, filename=str(path))
        except SyntaxError as exc:
            raise ValueError(f'{path}:{exc.lineno}: {exc.msg}') from exc
        env = {}
        for name, value, _ in assignments(tree.body):
            resolved = evaluate(value, env)
            if name.startswith('__rtlviz_'):
                continue
            if resolved is not None:
                env[name] = resolved
            else:
                env.pop(name, None)
        for node in tree.body:
            if isinstance(node, ast.ClassDef):
                definitions.setdefault(node.name, []).append((node, env))
    result = {}

    def schema(name, seen=frozenset()):
        if name in result:
            return result[name]
        if name in seen or len(definitions.get(name, [])) != 1:
            return {}, []
        node, env = definitions[name][0]
        defaults, positions = {}, []
        for base in reversed(node.bases):
            inherited, ordered = schema(symbol(base), seen | {name})
            defaults.update(inherited)
            positions = ordered or positions
        init = next((n for n in node.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == '__init__'), None)
        if init is not None:
            # A forwarding constructor can rewrite kwargs in its body. Do not
            # assume superclass defaults survive arbitrary Python statements.
            defaults, positions = {}, []
            args = [*init.args.posonlyargs, *init.args.args]
            if args and args[0].arg == 'self':
                args = args[1:]
            if args:
                positions = [a.arg for a in args]
            for arg in args:
                defaults.pop(arg.arg, None)
            for arg, value in zip(args[len(args)-len(init.args.defaults):], init.args.defaults):
                defaults[arg.arg] = evaluate(value, env)
            for arg, value in zip(init.args.kwonlyargs, init.args.kw_defaults):
                defaults[arg.arg] = evaluate(value, env)
            # **kwargs forwarding can transform defaults in arbitrary Python.
            # Only literal declared defaults/explicit call arguments are facts.
        result[name] = defaults, positions
        return result[name]

    for name in definitions:
        if name.endswith('Register'):
            schema(name)
    return result


def parse_drivers(directory):
    directory = Path(directory)
    if not directory.is_dir():
        raise ValueError(f'{directory}:0: driver directory does not exist')
    paths = sorted(directory.glob('*.py'))
    if not paths:
        raise ValueError(f'{directory}:0: no Python driver modules found')
    # One level of sub-packages (e.g. PyRPL hardware_modules/iir/) whose
    # classes the package __init__ re-exports.
    paths += sorted(p for sub in sorted(directory.iterdir()) if sub.is_dir() and (sub / '__init__.py').is_file()
                    for p in sub.glob('*.py'))
    if not paths:
        raise ValueError(f'{directory}:0: no Python driver modules found')
    driver_paths = set(map(str, paths))
    support_paths = [directory.parent / name for name in ('modules.py', 'attributes.py')
                     if (directory.parent / name).is_file() and directory.parent / name not in paths]
    classes, globals_, manifest, disclosures = {}, {}, {}, []
    from .regmap_driver_ast import StaticReader
    reader = StaticReader()
    trees = {}
    for path in [*paths, *support_paths]:
        content = path.read_bytes()
        manifest[str(path.resolve())] = hashlib.sha256(content).hexdigest()
        try:
            tree = ast.parse(content, filename=str(path))
        except SyntaxError as exc:
            raise ValueError(f'{path}:{exc.lineno}: {exc.msg}') from exc
        trees[str(path)] = tree
        shadowed = {n.name for n in tree.body if isinstance(n, (ast.FunctionDef, ast.ClassDef))}
        shadowed.update(name for name, _, _ in assignments(tree.body))
        ordered_dict_names = {alias.asname or alias.name for node in tree.body
                              if isinstance(node, ast.ImportFrom) and node.level == 0
                              and node.module == 'collections' for alias in node.names
                              if alias.name == 'OrderedDict'}
        for node in tree.body:
            if isinstance(node, ast.Import):
                shadowed.update(alias.asname or alias.name.split('.')[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                for alias in node.names:
                    if alias.name == '*':
                        ordered_dict_names.clear()  # Unknown imported bindings.
                    elif not (node.level == 0 and node.module == 'collections' and alias.name == 'OrderedDict'):
                        shadowed.add(alias.asname or alias.name)
        env = {'__rtlviz_static_reader__': reader, '__rtlviz_shadowed__': shadowed,
               '__rtlviz_ordered_dict_names__': ordered_dict_names}
        globals_[str(path)] = env
        for node in tree.body:
            if isinstance(node, ast.FunctionDef):
                reader.functions.setdefault(node.name, []).append((node, env))
            elif isinstance(node, ast.Assign) and isinstance(node.value, ast.Lambda):
                for target in node.targets:
                    if isinstance(target, ast.Name):
                        reader.functions.setdefault(target.id, []).append((node.value, env))
    for path, tree in trees.items():
        env = globals_[path]
        reader.read_globals(tree.body, env)
        for node in tree.body:
            if isinstance(node, ast.ClassDef):
                key = (path, node.name)
                classes[key] = node
    by_name = {}
    for key in classes:
        by_name.setdefault(key[1], []).append(key)
    resolved_classes = {}
    own_attributes, own_descriptors, orders = {}, {}, {}

    def order(key, seen=frozenset()):
        if key in orders:
            return orders[key]
        if key in seen:
            return None
        parents = []
        for base in classes[key].bases:
            name = symbol(base)
            if name == 'object':
                continue
            local = (key[0], name)
            candidates = [local] if local in classes else by_name.get(name, [])
            if len(candidates) != 1:
                disclosures.append(f'{key[0]}:{classes[key].lineno}: {key[1]}: base {name} unavailable or ambiguous; inherited declarations may be missing')
                if len(classes[key].bases) > 1:
                    return None  # Unknown MRO may shadow known ancestors.
                continue
            parents.append(candidates[0])
        sequences = []
        for parent in parents:
            parent_order = order(parent, seen | {key})
            if parent_order is None:
                return None
            sequences.append(list(parent_order))
        sequences.append(list(parents))
        result = [key]
        while any(sequences):
            sequences = [s for s in sequences if s]
            candidate = next((s[0] for s in sequences if all(s[0] not in other[1:] for other in sequences)), None)
            if candidate is None:
                disclosures.append(f'{key[0]}:{classes[key].lineno}: {key[1]}: class MRO unresolved')
                return None
            result.append(candidate)
            sequences = [s[1:] if s[0] == candidate else s for s in sequences]
        orders[key] = result
        return result

    def resolve(key, seen=frozenset()):
        if key in resolved_classes:
            return resolved_classes[key]
        if key in seen:
            return {}, {}, []
        node = classes[key]
        env = dict(globals_[key[0]])
        declarations, bases = {}, []
        ancestors = (order(key) or [key])[1:]
        for parent in reversed(ancestors):
            resolve(parent, seen | {key})
            for name, value in own_attributes.get(parent, {}).items():
                if value is None:
                    env.pop(name, None)
                else:
                    env[name] = value
                    env[parent[1]+'.'+name] = value
            for name, value in own_descriptors.get(parent, {}).items():
                if value is None:
                    declarations.pop(name, None)
                else:
                    declarations[name] = value
            bases.append(parent)
        expression_env = {**globals_[key[0]], **{k: v for k, v in env.items() if '.' in k}}
        own_attributes[key], own_descriptors[key] = {}, {}
        # Class statements execute in order. In particular, an unresolved last
        # assignment replaces an earlier literal; forward references are not
        # silently made valid by a fixed-point evaluation.
        values = list(assignments(node.body))
        for name, value, line in values:
            if name.startswith('__rtlviz_'):
                continue
            result = evaluate(value, expression_env)
            own_attributes[key][name] = result
            if result is None:
                env.pop(name, None)
                env.pop(node.name + '.' + name, None)
                expression_env.pop(name, None)
            else:
                env[name] = result
                env[node.name + '.' + name] = result
                expression_env[name] = result
            if isinstance(value, ast.Call) and (symbol(value.func) or '').endswith('Register'):
                # Descriptor calls are evaluated when their declaring class is
                # defined, before any subclass constants can override them.
                declarations[name] = value, key[0], line, dict(expression_env)
                own_descriptors[key][name] = declarations[name]
            else:
                own_descriptors[key][name] = None
                declarations.pop(name, None)  # subclass overrides a descriptor
        resolved_classes[key] = env, declarations, bases
        return resolved_classes[key]

    schemas = constructor_schemas(directory, paths, manifest, disclosures)
    from .regmap_driver_instances import discover_instances, constructor_base
    instances = discover_instances(directory, classes, trees, manifest, disclosures)
    contexts = ([(item['key'], item) for item in instances] if instances is not None else
                [(key, None) for key in sorted(classes) if key[0] in driver_paths])
    entries, resolved_instances = [], []
    for key, instance in contexts:
        node = classes[key]
        env, declarations, _ = resolve(key)
        base = env.get('addr_base', env.get('_addr_base'))
        if type(base) is not int:
            base = None
            for ancestor in order(key) or [key]:
                prop = next((n for n in classes[ancestor].body if isinstance(n, ast.FunctionDef)
                             and n.name in ('addr_base', '_addr_base') and
                             any(symbol(d) == 'property' for d in n.decorator_list)), None)
                if prop is not None:
                    base = reader.property(prop, env, globals_[ancestor[0]])
                    break
        base_src = None
        if base is None and instance is not None:
            base, base_src = constructor_base(order(key) or [key], classes, reader, instance['name'])
        if instance is not None:
            resolved_instances.append(dict(name=instance['name'], module=key[1], addr_base=base,
                                           provenance=instance['provenance'], src=instance['src'], base_src=base_src))
        for name, (call, source, line, declaration_env) in sorted(declarations.items()):
            kwargs = {kw.arg: kw.value for kw in call.keywords if kw.arg is not None}
            kind = symbol(call.func)
            defaults, positions = schemas.get(kind, ({}, []))
            arguments = dict(defaults)
            supplied = {}
            if positions:
                for argument, value in zip(positions, call.args):
                    arguments[argument] = evaluate(value, declaration_env)
                    supplied[argument] = arguments[argument]
            elif call.args:
                arguments['address'] = evaluate(call.args[0], declaration_env)
                supplied['address'] = arguments['address']
            arguments.update({k: evaluate(v, declaration_env) for k, v in kwargs.items()})
            supplied.update({k: evaluate(v, declaration_env) for k, v in kwargs.items()})
            offset = arguments.get('address', arguments.get('addr'))
            # A descriptor's default word size is not a declaration that all
            # those bits are implemented in RTL. Compare explicit bits only.
            width = supplied.get('bits')
            width_explicit = 'bits' in supplied or kind == 'BoolRegister'
            bit = arguments.get('bit')
            shift = arguments.get('shift')
            if kind == 'BoolRegister':
                width = 1
                shift = bit if bit is not None else shift
            unknown_shift = ('shift' in arguments and arguments['shift'] is None or
                             kind == 'BoolRegister' and 'bit' in arguments and arguments['bit'] is None)
            if shift is None and not unknown_shift:
                shift = 0
            if type(shift) is not int:
                shift = None
            if type(offset) is not int:
                offset = None
            if type(width) is not int or width < 1 or width > 65536:
                width = None
            fields = [dict(lsb=shift, msb=shift+width-1)] if width is not None and shift is not None and 0 <= shift <= 65536 else None
            layout_unresolved = any(k.arg is None for k in call.keywords) or any(isinstance(a, ast.Starred) for a in call.args)
            if layout_unresolved:
                fields = None
                disclosures.append(f'{source}:{line}: {key[1]}.{name}: positional/**kwargs constructor semantics unresolved')
            address = base + offset if base is not None and offset is not None and base >= 0 and offset >= 0 else None
            item = dict(module=key[1], name=name, kind=kind, local_offset=offset,
                        addr_base=base, address=address, width=width, fields=fields,
                        width_explicit=width_explicit, layout_unresolved=layout_unresolved,
                        descriptor_default_bits=defaults.get('bits'), shift=shift,
                        width_note=None if width_explicit else 'width unspecified in driver',
                        encoding_note='Value encoding is not compared; only address and declared bits.',
                        src=dict(file=str(Path(source).resolve()), line=line),
                        confidence='inferred', inference='Static constructor convention; no Python execution.')
            if instance is not None:
                item.update(instance=instance['name'], naming_provenance=instance['provenance'],
                            instance_src=instance['src'], base_src=base_src)
            entries.append(item)
            if address is None or (width_explicit and fields is None) or layout_unresolved:
                disclosures.append(f'{source}:{line}: {key[1]}.{name}: address/base or bit layout unresolved')
    return dict(entries=entries, disclosures=sorted(set(disclosures)), manifest=manifest,
                instance_bindings=resolved_instances,
                address_functions=reader.address_functions(globals_))


def normalized_fields(fields):
    if fields is None:
        return None
    return sorted({i for field in fields for i in range(field['lsb'], field['msb']+1)})


def region_instances(base, rtl_entries, bus_base, decoded_mask):
    result = set()
    if type(base) is not int or not decoded_mask:
        return []
    relative = base - (bus_base or 0)
    if relative < 0:
        return []
    for entry in rtl_entries:
        mask = entry.get('rtl_address_mask', entry.get('address_mask'))
        offset = entry.get('rtl_offset', entry.get('address'))
        local = entry.get('local_offset')
        if (mask is not None and offset is not None and local is not None
                and not entry.get('indexed_by') and mask & decoded_mask == decoded_mask
                and ((relative + local) & mask) == offset):
            result.add(entry['instance'])
    return sorted(result)


def bind_address_helpers(rtl_entries, driver, bus_base, decoded_mask):
    """Separate evaluated helper codes from evidenced register-slave regions.

    A helper result is not a register declaration. In particular DSP_INPUTS
    also contains routing codes. Never manufacture driver entries/missing
    registers from that domain or bind through an indexed parent array alias.
    """
    functions = dict(driver.get('address_functions', {}))
    if 'dsp_addr_base' not in functions:
        return functions
    helper = dict(functions['dsp_addr_base'])
    values = helper.get('regions', [])
    bound, unbound = [], []
    bases = [r['addr_base'] for r in values]
    varying = 0
    for base in bases:
        varying |= base ^ bases[0]
    for value in values:
        instances = (region_instances(value['addr_base'], rtl_entries, bus_base, decoded_mask)
                     if decoded_mask is not None and varying & decoded_mask == varying else [])
        if instances:
            bound.append({**value, 'rtl_instances': sorted(instances),
                          'binding_evidence': 'Helper base plus observed local offset agrees on the complete RTL-decoded bus window; association inferred.'})
        else:
            unbound.append(value)
    helper.update(values=values, regions=bound, unbound_values=unbound,
                  coverage='Helper values are not register declarations; unbound routing/unknown codes do not create missing registers.')
    functions['dsp_addr_base'] = helper
    return functions


def multiword(fields, relative, candidates, rtl_entries, word_bits):
    """A driver value wider than the root data bus, read as consecutive bus
    words. Every word must exist in the same RTL scope with each wanted bit
    observed on a readable lane; otherwise the caller keeps the conflict."""
    if not word_bits or word_bits % 8 or not fields:
        return None
    top = max(fields)
    if top < word_bits or top >= word_bits * 16:
        return None
    scope = {(r.get('instance'), r.get('root_bus')) for _, r in candidates}
    if len(scope) != 1:
        return None
    chosen = []
    for word in range(top // word_bits + 1):
        wanted = {b - word*word_bits for b in fields if word*word_bits <= b < (word+1)*word_bits}
        if not wanted:
            continue
        address = relative + word*word_bits//8
        here = [(i, r) for i, r in enumerate(rtl_entries)
                if r.get('address') is not None and r.get('address_mask') is not None
                and (address & r.get('rtl_address_mask', r['address_mask'])) == r.get('rtl_offset', r['address'])
                and (r.get('instance'), r.get('root_bus')) in scope]
        lanes = set()
        for _, r in here:
            if r.get('access') in ('RO', 'R/W'):
                lanes |= set(normalized_fields(r.get('read_fields') or r.get('fields')) or [])
        if not here or not wanted <= lanes:
            return None
        chosen.extend(here)
    return chosen or None


def driver_diff(rtl_entries, driver, *, bus_base=None, decoded_mask=None, word_bits=None):
    """Compare address/bit evidence. Names remain labels, not connectivity.

    A driver field may select a subset of a wider RTL storage word. Conversely,
    equal-width disjoint bit layouts conflict. Omitted widths are address-only
    matches; explicitly unknown bit expressions remain unverified.
    """
    matches, conflicts, driver_only, unverified, width_unspecified = [], [], [], [], []
    instance_bindings = [{**item, 'rtl_instances': region_instances(item.get('addr_base'), rtl_entries, bus_base, decoded_mask),
                          'binding_evidence': 'Composed address region; no RTL instance-name guessing.'}
                         for item in driver.get('instance_bindings', [])]
    bindings = {item['name']: item for item in instance_bindings}
    used = set()
    for entry in driver['entries']:
        if entry.get('instance') in bindings:
            entry = {**entry, 'rtl_instances': bindings[entry['instance']]['rtl_instances']}
        address = entry['address']
        if address is None:
            unverified.append(dict(driver=entry, reason='driver base/address unresolved'))
            continue
        relative = address if bus_base is None else address-bus_base
        candidates = [(i, rtl) for i, rtl in enumerate(rtl_entries)
                      if rtl.get('address') is not None and rtl.get('address_mask') is not None
                      and relative >= 0
                      and (relative & rtl.get('rtl_address_mask', rtl['address_mask'])) == rtl.get('rtl_offset', rtl['address'])]
        if not candidates:
            named = [(i, r) for i, r in enumerate(rtl_entries) if r.get('address') is not None
                     and 'instance' not in entry
                     and r.get('address_status') == 'resolved'
                     and re.sub(r'\[.*$', '', r['name']).rsplit('.', 1)[-1] == entry['name']]
            if len(named) == 1:
                used.add(named[0][0])
                conflicts.append(dict(driver=entry, rtl=[named[0][1]],
                                      reason='address disagreement; association by unique name is inferred'))
            else:
                driver_only.append(entry)
            continue
        # Multiple independent bus roots / overlapping instances cannot be
        # matched by address alone. Do not pick the first plausible candidate.
        scopes = {(r.get('instance'), r.get('root_bus')) for _, r in candidates}
        used.update(i for i, _ in candidates)
        if len(scopes) > 1:
            unverified.append(dict(driver=entry, rtl=[r for _, r in candidates], reason='ambiguous RTL address'))
            continue
        fields = normalized_fields(entry['fields'])
        unspecified = entry.get('width_explicit') is False and not entry.get('layout_unresolved')
        # AXI WSTRB commonly splits one storage word into byte-sized IR
        # registers. Compare the union of evidenced lanes at this address.
        rtl_fields = set().union(*(set(normalized_fields(r.get('fields')) or []) for _, r in candidates))
        readable = [(i, r) for i, r in candidates if r.get('access') in ('RO', 'R/W')]
        read_fields = set().union(*(set(normalized_fields(r.get('read_fields') or r.get('fields')) or []) for _, r in readable))
        compatible = (candidates if unspecified or (fields is not None and set(fields) <= rtl_fields
                      and (not readable or set(fields) <= read_fields)) else [])
        if compatible:
            used.update(i for i, _ in compatible)
            matches.append(dict(driver=entry, rtl=[r for _, r in compatible],
                                field_evidence='width unspecified in driver; address only' if unspecified else 'union of observed lanes at this address',
                                address_evidence='masked decode' if any(r['address_status'] != 'resolved' for _, r in compatible) else 'resolved'))
            if unspecified:
                width_unspecified.append(dict(driver=entry, reason='width unspecified in driver; no width compatibility claim'))
        elif fields is None:
            unverified.append(dict(driver=entry, rtl=[r for _, r in candidates], reason='driver bit layout unresolved'))
        else:
            words = multiword(fields, relative, candidates, rtl_entries, word_bits)
            if words is not None:
                used.update(i for i, _ in words)
                matches.append(dict(driver=entry, rtl=[r for _, r in words],
                                    field_evidence=(f'driver value spans consecutive {word_bits}-bit bus words; '
                                                    'low bits at the lowest address (byte addressing, inferred); '
                                                    'each word compared on its own observed read lanes'),
                                    address_evidence='masked decode' if any(r['address_status'] != 'resolved' for _, r in words) else 'resolved'))
                continue
            used.update(i for i, _ in candidates)
            conflicts.append(dict(driver=entry, rtl=[r for _, r in candidates], reason='width/bits conflict'))
    return dict(matches=matches, conflicts=conflicts, driver_only=driver_only,
                width_unspecified=width_unspecified, instance_bindings=instance_bindings,
                address_functions=bind_address_helpers(rtl_entries, driver, bus_base, decoded_mask),
                comparison=('RTL-decoded bits only; no PS mapping assumed' if bus_base is None else
                            'absolute driver address minus user bus_base, compared on RTL-decoded bits; undecoded aliases remain unverified'),
                coverage='Diff covers recognized static declarations and RTL patterns; missing entries may belong to disclosed unresolved logic.',
                rtl_only=[r for i, r in enumerate(rtl_entries) if i not in used and r.get('address') is not None],
                unresolved_rtl=[r for r in rtl_entries if r.get('address') is None],
                unverified=unverified, disclosures=driver['disclosures'],
                driver_manifest=driver['manifest'])
