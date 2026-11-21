"""Small, non-executing interpreter for static driver address expressions.

No import/eval/exec, comprehensions, loops, arbitrary methods or I/O. Unsupported
Python is unknown. This recognizes literal name tables and dsp_addr_base(name).
"""
import ast


class StaticReader:
    def __init__(self):
        self.functions = {}

    def read_globals(self, statements, env):
        """Literal declarations in order; unsupported mutations are unknown.

        Dropping every alias of an affected literal container prevents a stale
        table snapshot from being verified after an update/subscript write.
        Unknown module-level calls/control flow conservatively invalidate all
        current mutable tables. No statement is executed.
        """
        def invalidate(names=None):
            identities = {id(value) for name, value in env.items()
                          if not name.startswith('__rtlviz_') and isinstance(value, (list, dict))
                          and (names is None or name in names)}
            for name, value in list(env.items()):
                if not name.startswith('__rtlviz_') and id(value) in identities:
                    env.setdefault('__rtlviz_invalidated_tables__', set()).add(name)
                    env.pop(name, None)

        for node in statements:
            if isinstance(node, (ast.Assign, ast.AnnAssign)):
                targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                if all(isinstance(t, ast.Name) for t in targets):
                    value = self.value(node.value, env)
                    if value is None and node.value is not None and any(
                            isinstance(part, ast.Call) for part in ast.walk(node.value)):
                        invalidate()
                    for target in targets:
                        if target.id.startswith('__rtlviz_'):
                            continue
                        if value is None:
                            env.pop(target.id, None)
                        else:
                            env[target.id] = value
                else:
                    invalidate({part.id for target in targets for part in ast.walk(target)
                                if isinstance(part, ast.Name)})
                    if node.value is not None and any(isinstance(part, ast.Call) for part in ast.walk(node.value)):
                        invalidate()
                    for target in targets:
                        if isinstance(target, ast.Name) and not target.id.startswith('__rtlviz_'):
                            env.pop(target.id, None)
            elif isinstance(node, (ast.AugAssign, ast.Delete)):
                targets = node.targets if isinstance(node, ast.Delete) else [node.target]
                invalidate({part.id for target in targets for part in ast.walk(target)
                            if isinstance(part, ast.Name)})
                for target in targets:
                    if isinstance(target, ast.Name) and not target.id.startswith('__rtlviz_'):
                        env.pop(target.id, None)
            elif (isinstance(node, ast.Expr) and isinstance(node.value, ast.Call)) or isinstance(
                    node, (ast.If, ast.For, ast.While, ast.Try, ast.With)):
                invalidate()

    def value(self, node, env, depth=0):
        try:
            return self._value(node, env, depth)
        except (TypeError, ValueError, KeyError, IndexError, OverflowError):
            return None

    def _value(self, node, env, depth=0):
        if node is None or depth > 40:
            return None
        visit = lambda n: self.value(n, env, depth+1)
        if isinstance(node, ast.Constant) and type(node.value) in (int, str, bool):
            return node.value
        if isinstance(node, ast.Name):
            return env.get(node.id)
        if isinstance(node, (ast.List, ast.Tuple)):
            values = [visit(n) for n in node.elts]
            return (tuple(values) if isinstance(node, ast.Tuple) else values) if None not in values else None
        if isinstance(node, ast.Dict):
            keys, values = [visit(n) for n in node.keys], [visit(n) for n in node.values]
            if any(k is None or type(k) not in (str, int) for k in keys) or any(v is None for v in values):
                return None
            return dict(zip(keys, values))
        if isinstance(node, ast.Attribute):
            target = visit(node.value)
            if isinstance(target, dict):
                return target.get(node.attr)
            if isinstance(node.value, ast.Name):
                return env.get(node.value.id+'.'+node.attr)
            return None
        if isinstance(node, ast.Subscript):
            target, key = visit(node.value), visit(node.slice)
            if isinstance(target, dict) and type(key) in (str, int):
                return target.get(key)
            if isinstance(target, (list, tuple)) and type(key) is int and -len(target) <= key < len(target):
                return target[key]
            return None
        if isinstance(node, ast.BinOp):
            a, b = visit(node.left), visit(node.right)
            if type(a) is not int or type(b) is not int or abs(a) > 2**64 or abs(b) > 2**64:
                return None
            if isinstance(node.op, ast.Add): return a+b
            if isinstance(node.op, ast.Sub): return a-b
            if isinstance(node.op, ast.Mult): return a*b
            if isinstance(node.op, ast.BitOr): return a|b
            if isinstance(node.op, ast.BitAnd): return a&b
            if isinstance(node.op, ast.LShift) and 0 <= b <= 64: return a << b
            if isinstance(node.op, ast.RShift) and 0 <= b <= 64: return a >> b
            if isinstance(node.op, ast.Pow) and 0 <= b <= 32 and abs(a) <= 65536: return a**b
            return None
        if isinstance(node, ast.UnaryOp):
            value = visit(node.operand)
            if type(value) is int:
                if isinstance(node.op, ast.USub): return -value
                if isinstance(node.op, ast.UAdd): return value
                if isinstance(node.op, ast.Invert): return ~value
            if value is not None and isinstance(node.op, ast.Not): return not value
            return None
        if isinstance(node, ast.Compare) and len(node.ops) == 1:
            a, b = visit(node.left), visit(node.comparators[0])
            if a is None or b is None: return None
            op = node.ops[0]
            if isinstance(op, ast.Eq): return a == b
            if isinstance(op, ast.NotEq): return a != b
            if isinstance(op, ast.In) and isinstance(b, (list, tuple, dict, str)): return a in b
            if isinstance(op, ast.NotIn) and isinstance(b, (list, tuple, dict, str)): return a not in b
            return None
        if isinstance(node, ast.IfExp):
            condition = visit(node.test)
            return visit(node.body if condition else node.orelse) if condition is not None else None
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            name = node.func.id
            if (name in env.get('__rtlviz_ordered_dict_names__', set()) and name not in env
                    and name not in env.get('__rtlviz_shadowed__', set())):
                # Recognize the imported stdlib constructor's literal table
                # syntax without importing/calling it. Do not bless a user
                # function merely because it is spelled OrderedDict.
                if len(node.args) != 1 or node.keywords:
                    return None
                pairs = visit(node.args[0])
                if not isinstance(pairs, (list, tuple)) or any(
                        not isinstance(pair, (list, tuple)) or len(pair) != 2
                        or type(pair[0]) is not str or type(pair[1]) is not int for pair in pairs):
                    return None
                return dict(pairs)
            if name in ('dict', 'list', 'tuple', 'int') and name not in env and name not in env.get('__rtlviz_shadowed__', set()):
                args = [visit(n) for n in node.args]
                kwargs = {k.arg: visit(k.value) for k in node.keywords if k.arg is not None}
                if any(a is None for a in args) or any(v is None for v in kwargs.values()) or any(k.arg is None for k in node.keywords):
                    return None
                if name == 'dict' and len(args) <= 1:
                    if args and not isinstance(args[0], (list, tuple, dict)):
                        return None
                    return {**(dict(args[0]) if args else {}), **kwargs}
                if not kwargs and name in ('list', 'tuple') and len(args) == 1 and isinstance(args[0], (list, tuple, dict)):
                    return list(args[0]) if name == 'list' else tuple(args[0])
                if not kwargs and name == 'int' and 1 <= len(args) <= 2 and type(args[0]) in (int, str):
                    if isinstance(args[0], str) and len(args[0]) <= 256:
                        return int(*args)
                    return args[0] if len(args) == 1 else None
                return None
        if isinstance(node, ast.Call) and not node.keywords:
            args = [visit(n) for n in node.args]
            if any(a is None for a in args): return None
            if isinstance(node.func, ast.Name):
                return self.call(node.func.id, args, depth+1)
            if isinstance(node.func, ast.Attribute):
                target = visit(node.func.value)
                if node.func.attr == 'index' and isinstance(target, (list, tuple)) and len(args) == 1:
                    return target.index(args[0]) if args[0] in target else None
                if node.func.attr == 'get' and isinstance(target, dict) and len(args) in (1, 2):
                    return target.get(args[0], args[1] if len(args) == 2 else None)
        return None

    def body(self, statements, env, depth):
        if depth > 40:
            return None, None
        for node in statements:
            if isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
                continue  # docstring
            if isinstance(node, ast.Assign) and all(isinstance(t, ast.Name) for t in node.targets):
                value = self.value(node.value, env, depth+1)
                if value is None:
                    return None, None
                for target in node.targets: env[target.id] = value
            elif isinstance(node, ast.Return):
                return self.value(node.value, env, depth+1), True
            elif isinstance(node, ast.If):
                test = self.value(node.test, env, depth+1)
                if test is None: return None, None
                value, returned = self.body(node.body if test else node.orelse, env, depth+1)
                if returned is None: return None, None
                if returned: return value, True
            elif isinstance(node, ast.Try) and not node.finalbody:
                # Only the no-exception path is interpreted, and only when
                # every expression in it is statically known. Unknown/error
                # paths are not assigned a guessed exception-handler result.
                value, returned = self.body(node.body, env, depth+1)
                if returned is None: return None, None
                if returned: return value, True
                value, returned = self.body(node.orelse, env, depth+1)
                if returned is None: return None, None
                if returned: return value, True
            else:
                return None, None
        return None, False

    def call(self, name, args, depth=0):
        records = self.functions.get(name, [])
        if len(records) != 1 or depth > 40:
            return None
        function, globals_ = records[0]
        formal = [*function.args.posonlyargs, *function.args.args]
        if function.args.vararg or function.args.kwarg or len(formal) != len(args):
            return None
        env = {**globals_, **{p.arg: a for p, a in zip(formal, args)}}
        if isinstance(function, ast.Lambda):
            return self.value(function.body, env, depth+1)
        value, returned = self.body(function.body, env, depth+1)
        return value if returned else None

    def property(self, function, attributes, globals_=None):
        value, returned = self.body(function.body, {**(globals_ or {}), 'self': attributes}, 0)
        return value if returned and type(value) is int else None

    def address_functions(self, globals_by_file):
        """Verify the helper's finite literal name-table domain, never a base guess."""
        def strings(value):
            if isinstance(value, str): return {value}
            if isinstance(value, (list, tuple)):
                return set().union(*(strings(v) for v in value)) if value else set()
            if isinstance(value, dict):
                return set().union(*(strings(v) for v in value.keys())) if value else set()
            return set()
        names = set()
        for env in globals_by_file.values():
            for key, value in env.items():
                if not key.startswith('__rtlviz_'):
                    names.update(strings(value))
        records = self.functions.get('dsp_addr_base', [])
        # PyRPL can declare its module-name table inside the helper. Those
        # literals are a finite candidate domain too; the helper must still
        # evaluate successfully for each candidate before any address is used.
        for function, env in records:
            for node in ast.walk(function):
                if isinstance(node, (ast.List, ast.Tuple, ast.Dict)):
                    names.update(strings(self.value(node, env)))
        regions = []
        for name in sorted(names)[:4096]:
            value = self.call('dsp_addr_base', [name])
            if type(value) is int and value >= 0:
                regions.append(dict(name=name, addr_base=value))
        helper = dict(regions=regions, parsed_from_ast=len(records) == 1,
                      verified_from_ast=len(records) == 1 and bool(regions))
        if len(records) == 1 and not regions:
            # A located unsupported helper must remain inspectable even when
            # its source tree is present only in the reviewer's WSL checkout.
            # This is diagnostic syntax, never an evaluated address claim.
            function, env = records[0]
            syntax = ast.dump(function, include_attributes=False)
            helper['unresolved_ast'] = syntax[:12000]
            helper['unresolved_ast_truncated'] = len(syntax) > 12000
            helper['candidate_names'] = sorted(names)[:4096]
            helper['invalidated_tables'] = sorted(env.get('__rtlviz_invalidated_tables__', set()))
        return dict(dsp_addr_base=helper)
