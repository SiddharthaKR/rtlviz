"""Finite PyRPL instance declarations from its class list and naming rule.

No imports or constructors execute. Any different list, naming or creation
shape is disclosed rather than substituted with guessed class/instance names.
"""
import ast
from collections import Counter
import hashlib


NAMING_RULE = '''
def get_unique_name_list_from_class_list(cls_list):
    all_names = [cls.__name__.lower() for cls in cls_list]
    final_names = []
    for name in all_names:
        occurences = all_names.count(name)
        if occurences == 1:
            final_names.append(name)
        else:
            for i in range(occurences):
                if name + str(i) not in final_names:
                    final_names.append(name + str(i))
                    break
    return final_names
'''
CREATION_RULE = '''
def makemodules(self):
    names = get_unique_name_list_from_class_list(self.cls_modules)
    for cls, name in zip(self.cls_modules, names):
        self.makemodule(name, cls)
'''


def body_shape(function):
    return [ast.dump(n, include_attributes=False) for n in function.body if not (
        isinstance(n, ast.Expr) and isinstance(n.value, ast.Constant) and isinstance(n.value.value, str))]


def factory_class(tree, name):
    """`name = f(...)` where module-level f defines exactly one class C and its
    only return is `return C`: the produced class's __name__ is C.

    Returns (C, line) or None. The produced class's registers are not
    evaluated (that would need executing the factory's arguments)."""
    if tree is None:
        return None
    writes = [n for n in tree.body if isinstance(n, (ast.Assign, ast.AnnAssign, ast.AugAssign))
              and any(isinstance(t, ast.Name) and t.id == name
                      for t in (n.targets if isinstance(n, ast.Assign) else [n.target]))]
    if len(writes) != 1 or not isinstance(writes[0], ast.Assign) or len(writes[0].targets) != 1:
        return None
    call = writes[0].value
    if not (isinstance(call, ast.Call) and isinstance(call.func, ast.Name)):
        return None
    functions = [n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.ClassDef, ast.AsyncFunctionDef))
                 and n.name == call.func.id]
    if len(functions) != 1 or not isinstance(functions[0], ast.FunctionDef) or functions[0].decorator_list:
        return None
    function = functions[0]
    defined = [n for n in function.body if isinstance(n, ast.ClassDef)]

    def own_scope(node):
        # The factory's own statements; nested class/def bodies are separate
        # scopes (their returns/calls do not affect the produced class name),
        # but class-level __name__ assignments are still checked below.
        for child in ast.iter_child_nodes(node):
            yield child
            if not isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
                yield from own_scope(child)

    scope = list(own_scope(function))
    class_level = [n for c in defined for n in c.body]
    returns = [n for n in scope if isinstance(n, ast.Return)]
    if any(isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id in ('__name__', '__qualname__')
                                             for t in n.targets) for n in class_level):
        return None
    if (len(defined) != 1 or defined[0].decorator_list or len(returns) != 1 or returns[0] is not function.body[-1]
            or not isinstance(returns[0].value, ast.Name) or returns[0].value.id != defined[0].name
            or any(isinstance(n, ast.Assign) and any(isinstance(p, ast.Attribute) and p.attr in ('__name__', '__qualname__')
                   for t in n.targets for p in ast.walk(t)) for n in scope)
            or any(isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in ('type', 'setattr')
                   for n in scope)):
        return None
    return defined[0].name, writes[0].lineno


def package_exports(directory, classes, trees, depth):
    """Class names a package's __init__.py re-exports with relative imports.

    A submodule is either `<name>.py` or a sub-package `<name>/__init__.py`,
    whose own re-exports are followed (bounded). Names rebound later in the
    __init__ are dropped rather than guessed."""
    init = trees.get(str(directory / '__init__.py'))
    exports = {}
    if init is None or depth > 8:
        return exports
    for node in init.body:
        if not (isinstance(node, ast.ImportFrom) and node.level == 1 and node.module):
            continue
        target = directory.joinpath(*node.module.split('.'))
        nested = package_exports(target, classes, trees, depth+1) if str(target / '__init__.py') in trees else {}
        for alias in node.names:
            key = (str(target.with_suffix('.py')), alias.name)
            if key in classes:
                found = [key]
            else:
                factory = factory_class(trees.get(key[0]), alias.name)
                found = [(key[0], alias.name, *factory)] if factory else nested.get(alias.name, [])
            for item in found:
                exports.setdefault(alias.asname or alias.name, []).append(item)
    for node in init.body:
        if isinstance(node, (ast.Assign, ast.AnnAssign, ast.AugAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            for target in targets:
                if isinstance(target, ast.Name):
                    exports.pop(target.id, None)
    return exports


def discover_instances(directory, classes, trees, manifest, disclosures):
    board, utils = directory.parent / 'redpitaya.py', directory.parent / 'pyrpl_utils.py'
    if not board.is_file():
        return None  # Ordinary driver directories retain class-level analysis.

    def fail(message):
        disclosures.append(f'{board}:0: {message}; driver instance binding unavailable')
        return None

    parsed = {}
    for path in (board, utils):
        if not path.is_file():
            return fail(f'naming source missing: {path.name}')
        content = path.read_bytes()
        manifest[str(path.resolve())] = hashlib.sha256(content).hexdigest()
        try:
            parsed[path] = ast.parse(content, filename=str(path))
        except SyntaxError as exc:
            raise ValueError(f'{path}:{exc.lineno}: {exc.msg}') from exc
    rules = [n for n in parsed[utils].body if isinstance(n, ast.FunctionDef)
             and n.name == 'get_unique_name_list_from_class_list']
    expected = ast.parse(NAMING_RULE).body[0]
    if len(rules) != 1 or rules[0].decorator_list or ast.dump(rules[0].args) != ast.dump(expected.args) or body_shape(rules[0]) != body_shape(expected):
        return fail('unsupported PyRPL unique-name rule shape')
    boards = [n for n in parsed[board].body if isinstance(n, ast.ClassDef) and n.name == 'RedPitaya']
    if len(boards) != 1 or boards[0].decorator_list:
        return fail('RedPitaya declaration missing or ambiguous')
    creators = [n for n in boards[0].body if isinstance(n, ast.FunctionDef) and n.name == 'makemodules']
    if len(creators) != 1 or creators[0].decorator_list or body_shape(creators[0]) != body_shape(ast.parse(CREATION_RULE).body[0]):
        return fail('unsupported makemodules creation rule shape')
    expressions = [n.value for n in boards[0].body if isinstance(n, ast.Assign)
                   and any(isinstance(t, ast.Name) and t.id == 'cls_modules' for t in n.targets)]
    if len(expressions) != 1:
        return fail('cls_modules assignment missing or ambiguous')
    if any(isinstance(n, (ast.AugAssign, ast.AnnAssign)) and isinstance(n.target, ast.Name)
           and n.target.id == 'cls_modules' for n in boards[0].body):
        return fail('cls_modules has unsupported additional writes')
    if not any(isinstance(n, ast.ImportFrom) and n.level == 1 and n.module == 'pyrpl_utils'
               and any(a.name == 'get_unique_name_list_from_class_list' and a.asname in (None, a.name)
                       for a in n.names) for n in parsed[board].body):
        return fail('naming-rule import is unresolved')
    namespaces = set()
    for node in parsed[board].body:
        if isinstance(node, ast.ImportFrom) and node.level == 1 and node.module is None:
            namespaces.update(a.asname or a.name for a in node.names if a.name == directory.name)
        if isinstance(node, ast.Import):
            namespaces.update(a.asname for a in node.names
                              if a.name == directory.parent.name+'.'+directory.name and a.asname)
    for node in parsed[board].body:
        if isinstance(node, (ast.Assign, ast.AnnAssign, ast.AugAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            names = {t.id for t in targets if isinstance(t, ast.Name)}
            if 'get_unique_name_list_from_class_list' in names:
                return fail('naming-rule binding was replaced')
            namespaces.difference_update(names)
    exports = package_exports(directory, classes, trees, 0)

    def evaluate(node):
        if isinstance(node, ast.List):
            result = []
            for item in node.elts:
                if not (isinstance(item, ast.Attribute) and isinstance(item.value, ast.Name)
                        and item.value.id in namespaces and len(exports.get(item.attr, [])) == 1):
                    return None
                result.append(exports[item.attr][0])
            return result
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
            a, b = evaluate(node.left), evaluate(node.right)
            return a+b if a is not None and b is not None and len(a)+len(b) <= 4096 else None
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Mult):
            for values, count in ((node.left, node.right), (node.right, node.left)):
                if isinstance(count, ast.Constant) and type(count.value) is int and 0 <= count.value <= 4096:
                    result = evaluate(values)
                    return result*count.value if result is not None and len(result)*count.value <= 4096 else None
        return None

    class_list = evaluate(expressions[0])
    if class_list is None:
        return fail('unsupported cls_modules list/concatenation/repetition or unresolved class export')
    lower = [(classes[key].name if len(key) == 2 else key[2]).lower() for key in class_list]
    counts, used, instances = Counter(lower), set(), []
    for key, name in zip(class_list, lower):
        if counts[name] != 1:
            name = next((name+str(i) for i in range(counts[name]) if name+str(i) not in used), None)
        if name is None or name in used:
            return fail('class-list naming collision')
        used.add(name)
        if len(key) != 2:
            # Factory-produced class: the name is known, its registers are not
            # evaluated statically. Disclosed, never guessed.
            disclosures.append(f'{key[0]}:{key[3]}: {key[1]} is produced by a class factory (class {key[2]}); '
                               f'instance {name} is named but its registers are not statically evaluated')
            continue
        instances.append(dict(key=key, name=name, provenance='PyRPL naming convention, statically evaluated',
                              src=dict(file=str(board.resolve()), line=expressions[0].lineno)))
    return instances


def constructor_base(class_order, classes, reader, name):
    """Recognize the actual inherited self.addr_base=dsp_addr_base(name)."""
    for index, key in enumerate(class_order):
        init = next((n for n in classes[key].body if isinstance(n, ast.FunctionDef) and n.name == '__init__'), None)
        if init is None:
            continue
        if init.decorator_list:
            return None, None
        writes = [(node, target) for node in ast.walk(init) if isinstance(node, ast.Assign)
                  for target in node.targets if isinstance(target, ast.Attribute)
                  and isinstance(target.value, ast.Name) and target.value.id == 'self'
                  and target.attr in ('addr_base', '_addr_base')]
        args = [a.arg for a in [*init.args.posonlyargs, *init.args.args]]
        if len(writes) > 1:
            return None, None
        if not writes and len([part for part in ast.walk(init) if isinstance(part, ast.Call)
                               and isinstance(part.func, ast.Attribute) and part.func.attr == '__init__']) != 1:
            return None, None
        forwarding_parameters = {a.arg for a in (init.args.vararg, init.args.kwarg) if a is not None}
        for node in init.body:
            if isinstance(node, (ast.Return, ast.Raise, ast.If, ast.For, ast.While, ast.Try, ast.With)):
                return None, None  # No unconditional reaching assignment/call.
            if isinstance(node, (ast.Assign, ast.AnnAssign, ast.AugAssign)):
                targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                if any(isinstance(part, ast.Name) and part.id in {'name', *forwarding_parameters}
                       for target in targets for part in ast.walk(target)):
                    return None, None  # The incoming instance name was changed.
                if any(isinstance(part, ast.Call) and any(isinstance(value, ast.Name)
                       and value.id in forwarding_parameters for value in ast.walk(part)) for part in ast.walk(node)):
                    return None, None
            if writes and node is writes[0][0]:
                value = node.value
                if ('name' not in args[1:] or not isinstance(value, ast.Call) or value.keywords
                        or not isinstance(value.func, ast.Name) or value.func.id != 'dsp_addr_base'
                        or len(value.args) != 1 or not isinstance(value.args[0], ast.Name) or value.args[0].id != 'name'):
                    return None, None
                base = reader.call('dsp_addr_base', [name])
                return (base if type(base) is int and base >= 0 else None), dict(file=str(key[0]), line=node.lineno)
            if not (isinstance(node, ast.Expr) and isinstance(node.value, ast.Call)):
                continue
            call = node.value
            if not (isinstance(call.func, ast.Attribute) and call.func.attr == '__init__'):
                if any(isinstance(part, ast.Name) and part.id in forwarding_parameters for part in ast.walk(call)):
                    return None, None
                continue
            owner, start, passed = call.func.value, index+1, call.args
            if isinstance(owner, ast.Call) and isinstance(owner.func, ast.Name) and owner.func.id == 'super':
                if owner.keywords or (owner.args and not (len(owner.args) == 2
                        and isinstance(owner.args[0], ast.Name) and owner.args[0].id == key[1]
                        and isinstance(owner.args[1], ast.Name) and owner.args[1].id == 'self')):
                    return None, None
            elif isinstance(owner, ast.Name):
                targets = [j for j in range(index+1, len(class_order)) if class_order[j][1] == owner.id]
                if len(targets) != 1 or not passed or not isinstance(passed[0], ast.Name) or passed[0].id != 'self':
                    continue
                start, passed = targets[0], passed[1:]
            else:
                continue
            if writes:
                # A forwarding call before a later assignment cannot stand in
                # for that assignment's argument/reachability proof.
                return None, None
            direct = ('name' in args[1:] and (
                len(passed) == 2 and isinstance(passed[1], ast.Name) and passed[1].id == 'name' and not call.keywords
                or len(passed) <= 1 and all(k.arg is not None for k in call.keywords)
                and len([k for k in call.keywords if k.arg == 'name']) == 1
                and any(k.arg == 'name' and isinstance(k.value, ast.Name) and k.value.id == 'name' for k in call.keywords)))
            forwarded = (init.args.vararg is not None and init.args.kwarg is not None and len(passed) == 1
                         and isinstance(passed[0], ast.Starred) and isinstance(passed[0].value, ast.Name)
                         and passed[0].value.id == init.args.vararg.arg and len(call.keywords) == 1
                         and call.keywords[0].arg is None and isinstance(call.keywords[0].value, ast.Name)
                         and call.keywords[0].value.id == init.args.kwarg.arg)
            if direct or forwarded:
                return constructor_base(class_order[start:], classes, reader, name)
            return None, None
        return None, None  # An overriding constructor without forwarding.
    return None, None
