"""Dedicated v1 FSM analysis. Extraction runs only in a disposable Yosys process.

Results are an additive analysis payload, not an extension of the frozen P2 IR.
No MCP tools or general stage-indexed path conditions are implemented here.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import re
import tempfile

from .frontend import FrontendError, quote, run
from .fsm_conditions import display_transitions
from .fsm_netlist import ControlNetlist, integer


def _condition(pattern, inputs, *, lsb_first=True):
    values = reversed(pattern) if lsb_first else pattern
    terms = [f'{inputs.get(i, "ctrl[" + str(i) + "]")}={bit}'
             for i, bit in enumerate(values) if bit in '01']
    return ' & '.join(terms) or 'always'


def _validate(machine):
    states = machine['states']
    if machine['reset_state'] is not None and machine['reset_state'] not in states:
        raise ValueError('FSM reset references an absent state')
    for transition in machine['transitions']:
        if transition['source'] not in states or transition['target'] not in states:
            raise ValueError('FSM transition references an absent state')
        if set(transition['pattern']) - set('01-xX'):
            raise ValueError('Invalid FSM control pattern')
        if set(transition['output']) - set('01-xX'):
            raise ValueError('Invalid FSM output pattern')
    return machine


def parse_fsm_info(text):
    """Parse Yosys fsm_info logs, retaining raw encodings and control cubes.

    Input bit 0 is the RIGHTMOST character of a Yosys bit-vector literal.
    The parser is independent of Yosys and accepts multiple module/FSM blocks.
    """
    machines = []
    current = None
    section = None
    for line in text.splitlines():
        heading = re.search(r"FSM `([^']+)' from module `([^']+)':", line)
        if heading:
            current = dict(name=heading[1], module=heading[2].lstrip('\\'), signal=None,
                           inputs={}, states={}, reset_state=None, transitions=[])
            machines.append(current)
            section = None
            continue
        if current is None:
            continue
        signal = re.search(r'Information on FSM .*?\((.*?)\):', line)
        if signal:
            current['signal'] = signal[1].lstrip('\\')
        if 'Input signals:' in line:
            section = 'inputs'
        elif 'Output signals:' in line:
            section = 'outputs'
        elif 'State encoding:' in line:
            section = 'states'
        elif 'Transition Table' in line:
            section = 'transitions'
        elif section == 'inputs':
            match = re.match(r'\s*(\d+):\s*(.*\S)', line)
            if match:
                current['inputs'][int(match[1])] = match[2].lstrip('\\')
        elif section == 'states':
            match = re.match(r"\s*(\d+):\s*\d+'([01xX-]+)(.*)", line)
            if match:
                current['states'][match[1]] = {'encoding': match[2]}
                if 'RESET' in match[3]:
                    current['reset_state'] = match[1]
        elif section == 'transitions':
            match = re.match(r"\s*\d+:\s*(\d+)\s+\d+'([01xX-]*)\s*->\s*(\d+)\s+\d+'([01xX-]*)", line)
            if match:
                current['transitions'].append(dict(source=match[1], target=match[3],
                    pattern=match[2], output=match[4], condition=_condition(match[2], current['inputs'])))
    for machine in machines:
        if not machine['states'] or not machine['transitions']:
            raise ValueError('Incomplete fsm_info state/transition table')
        _validate(machine)
    return machines


def parse_kiss2(text, input_names=()):
    """Parse a KISS2 export; optional names are in left-to-right cube order.

    KISS2 alone has no original encodings or signal names: these stay unknown.
    """
    machine = dict(name='kiss2', module=None, inputs=dict(enumerate(input_names)),
                   states={}, reset_state=None, transitions=[])
    directives = {}
    for line in text.splitlines():
        parts = line.split('#', 1)[0].split()
        if not parts:
            continue
        if parts[0].startswith('.'):
            if len(parts) == 2:
                directives[parts[0]] = parts[1]
            continue
        if len(parts) != 4:
            raise ValueError('Malformed KISS2 transition')
        pattern, source, target, output = parts
        machine['states'].setdefault(source, {'encoding': None})
        machine['states'].setdefault(target, {'encoding': None})
        machine['transitions'].append(dict(source=source, target=target, pattern=pattern,
            output=output, condition=_condition(pattern, machine['inputs'], lsb_first=False)))
    for directive, actual in (('.s', len(machine['states'])), ('.p', len(machine['transitions']))):
        if directive not in directives or int(directives[directive]) != actual:
            raise ValueError(f'Incomplete KISS2 {directive} count')
    for directive, field in (('.i', 'pattern'), ('.o', 'output')):
        if directive not in directives or any(len(t[field]) != int(directives[directive])
                                               for t in machine['transitions']):
            raise ValueError(f'Invalid KISS2 {directive} width')
    machine['reset_state'] = directives.get('.r')
    return _validate(machine)


def _from_cell(name, module, cell):
    """Decode the stable $fsm JSON parameters (also covers zero-width controls)."""
    p = cell['parameters']
    n = lambda key: integer(p[key])
    width, count = n('STATE_BITS'), n('STATE_NUM')
    in_width, out_width = n('CTRL_IN_WIDTH'), n('CTRL_OUT_WIDTH')
    state_table, transition_table = p['STATE_TABLE'], p['TRANS_TABLE']
    log_width = (count - 1).bit_length()
    stride = 2 * log_width + in_width + out_width
    if len(state_table) != width * count or len(transition_table) != stride * n('TRANS_NUM'):
        raise ValueError('Malformed $fsm table width')
    chunk = lambda text, start, size: text[len(text)-start-size:len(text)-start] if size else ''
    states = {str(i): {'encoding': chunk(state_table, i * width, width)} for i in range(count)}
    reset = n('STATE_RST')
    machine = dict(name=name, module=module, signal=None, states=states,
                   reset_state=str(reset) if reset is not None and reset < count else None,
                   inputs={}, transitions=[])
    for i in range(n('TRANS_NUM')):
        data = chunk(transition_table, i * stride, stride)
        # Yosys packs {state_in, ctrl_in, state_out, ctrl_out} MSB first.
        pos = 0
        source = str(int(data[pos:pos+log_width], 2) if log_width else 0); pos += log_width
        pattern = data[pos:pos+in_width]; pos += in_width
        target = str(int(data[pos:pos+log_width], 2) if log_width else 0); pos += log_width
        machine['transitions'].append(dict(source=source, target=target, pattern=pattern,
                                           output=data[pos:], condition='unresolved'))
    return _validate(machine)


def _state_identity(machine, netlist):
    name = machine.get('signal')
    nets = netlist.module.get('netnames', {})
    if name not in nets:
        # fsm_extract's generated cell normally embeds the original state name.
        matches = [key for key in nets if f'\\{key}$' in machine['name']]
        name = matches[0] if len(matches) == 1 else None
    if name is None:
        return None, {}
    bits = tuple(nets[name]['bits'])
    register = netlist.leaves.get(bits)
    attributes = nets[name].get('attributes', {})
    labels = {key[len('enum_value_'):]: str(value).lstrip('\\').split('::')[-1]
              for key, value in attributes.items() if key.startswith('enum_value_')}
    mapping = {}
    for index, state in machine['states'].items():
        encoding = state['encoding']
        # Match numerically too: slang can pad enum attribute keys.
        candidates = [label for code, label in labels.items()
                      if integer(code) is not None and integer(code) == integer(encoding)]
        mapping[index] = candidates[0] if len(candidates) == 1 else index
    return register, mapping


def _matches(pattern, controls, netlist, env):
    unknown = False
    for bit, signal in zip(reversed(pattern), controls):
        if bit not in '01':
            continue
        value = netlist.value([signal], env)
        if value is None:
            unknown = True
        elif value != int(bit):
            return False
    return None if unknown else True


def remap_fsm_controls(cell, before, after):
    """JSON bit integers are snapshot-local; join by wire name and bit offset.

    Refuse unlocated/ambiguous identities rather than interpreting a coincident
    integer in a different snapshot. This applies to the FSM clock as well.
    """
    identities = {}
    for name, net in after.get('netnames', {}).items():
        old = before.get('netnames', {}).get(name)
        if old and len(old['bits']) == len(net['bits']):
            for new_bit, old_bit in zip(net['bits'], old['bits']):
                if isinstance(new_bit, int):
                    identities.setdefault(new_bit, set()).add(old_bit)

    def locate(bit):
        if not isinstance(bit, int):
            return bit
        candidates = identities.get(bit, set())
        if len(candidates) != 1:
            raise ValueError('FSM control wire identity unavailable or ambiguous across JSON snapshots')
        return next(iter(candidates))

    return {**cell, 'connections': {port: [locate(bit) for bit in bits]
            if port in ('CTRL_IN', 'CLK', 'ARST') else bits
            for port, bits in cell['connections'].items()}}


def _counter_dwell(machine, state, register, controls, netlist, state_register, env):
    """Infer a single monotone counter with a proven predecessor load.

    No arbitrary circuit simulation: require feedback arithmetic, one changing
    register, a unique load and deterministic state-local exit. Cap inference.
    """
    if not netlist.arithmetic_update(register):
        return None
    transitions = machine['transitions']
    incoming = {t['source'] for t in transitions if t['target'] == state and t['source'] != state}
    loads = set()
    symbolic_loads = set()
    for predecessor in incoming:
        local = {**env, state_register: integer(machine['states'][predecessor]['encoding'])}
        load = netlist.next_value(register, local)
        if load is None:
            signal = netlist.load_signal(register, local)
            if signal:
                symbolic_loads.add(signal)
            else:
                return None
        else:
            loads.add(load)
    if symbolic_loads:
        if loads or len(symbolic_loads) != 1:
            return None
        signal = next(iter(symbolic_loads))
        declaration = (netlist.module.get('ports', {}).get(signal)
                       or netlist.module.get('netnames', {}).get(signal, {}))
        if declaration.get('signed', False):
            return None
        # Only descending-to-zero symbolic counters are supported. Establish
        # terminal and adjacent behavior; do not invent general symbolic algebra.
        local = {**env, state_register: integer(machine['states'][state]['encoding'])}
        outgoing = [t for t in transitions if t['source'] == state]
        if (not netlist.decrements_to_zero(register, local)
                or not all(netlist.zero_tests_only([bit], register) for bit in controls)):
            return None
        targets = []
        for value in (0, 1, 2):
            local[register] = value
            matches = [_matches(t['pattern'], controls, netlist, local) for t in outgoing]
            if None in matches:
                return None
            targets.append({t['target'] for t, matched in zip(outgoing, matches) if matched})
            if value and netlist.next_value(register, local) != value - 1:
                return None
        # Require a literal == 0/!counter comparator as well as sample behavior.
        comparisons = [netlist.describe([bit]) for bit in controls
                       if register in netlist.dependencies([bit])]
        if (targets[0] and state not in targets[0] and targets[1:] == [{state}, {state}]
                and any(text in (f'({register} == 0)', f'!({register})') for text in comparisons)):
            return dict(dwell='N + 1', inferred=True, classification='counter-inferred',
                        counter=register, symbolic_terms={'N': next(iter(symbolic_loads))}, step=-1,
                        assumption='N is the unsigned counter load sampled on entry')
        return None
    if len(loads) != 1:
        return None
    value = next(iter(loads))
    local = {**env, state_register: integer(machine['states'][state]['encoding'])}
    outgoing = [t for t in transitions if t['source'] == state]
    visited = set()
    step = None
    for clocks in range(1, 65537):
        if value in visited:
            return None
        visited.add(value)
        local[register] = value
        active = [t for t in outgoing if _matches(t['pattern'], controls, netlist, local) is True]
        unresolved = any(_matches(t['pattern'], controls, netlist, local) is None for t in outgoing)
        if unresolved or not active:
            return None
        targets = {t['target'] for t in active}
        if targets == {state}:
            new = netlist.next_value(register, local)
            if new is None or new == value:
                return None
            delta = new - value
            if step is not None and delta != step:
                return None
            step, value = delta, new
        elif state not in targets and len(targets) == 1:
            return dict(dwell=clocks, inferred=True, classification='counter-inferred',
                        counter=register, load=next(iter(loads)), step=step)
        else:
            return None
    return None


def _enrich(machine, cell, raw, original=None, enum_records=None):
    netlist = ControlNetlist(raw)
    register, labels = _state_identity(machine, netlist)
    machine['state_names_provenance'] = ('Yosys enum_value attributes' if register else
        'unavailable: state register identity not located; encodings shown')
    if register and (not labels or all(name == index for index, name in labels.items())):
        record = (enum_records or {}).get(register)
        if record:
            labels = {index: record['labels'].get(integer(facts['encoding']), index)
                      for index, facts in machine['states'].items()}
            machine['state_names_provenance'] = record['provenance']
        else:
            machine['state_names_provenance'] = 'unavailable: enum names not retained or recovered; encodings shown'
    controls = cell['connections'].get('CTRL_IN', [])
    if any(len(t['pattern']) != len(controls) for t in machine['transitions']):
        raise ValueError('FSM control width does not match worker netlist')
    machine['inputs'] = {i: netlist.describe([bit]) for i, bit in enumerate(controls)}
    machine['warnings'] = []
    machine['outputs'] = {}
    machine['timing'] = []
    machine['state_register'] = register
    original_netlist = ControlNetlist(original or raw)
    env = {**original_netlist.reset_environment(), **netlist.reset_environment()}
    original_register = original_netlist.registers.get(register, {})
    original_params = original_register.get('parameters', {})
    if machine['reset_state'] is None:
        reset_value = next((integer(original_params[p]) for p in ('ARST_VALUE', 'SRST_VALUE')
                            if p in original_params), None)
        reset_states = [i for i, state in machine['states'].items()
                        if reset_value is not None and integer(state['encoding']) == reset_value]
        if len(reset_states) == 1:
            machine['reset_state'] = reset_states[0]
    port_inputs = {name for name, port in raw.get('ports', {}).items() if port['direction'] == 'input'}
    for t in machine['transitions']:
        t['condition'] = _condition(t['pattern'], machine['inputs'])
    # Presentation-only edges: substitute the source state and the deasserted reset,
    # drop impossible cubes, merge parallel edges. machine['transitions'] stays exact.
    machine['display_transitions'] = display_transitions(machine, controls, netlist, register, env)
    for index, facts in machine['states'].items():
        outgoing = [t for t in machine['transitions'] if t['source'] == index]
        exits = [t for t in outgoing if t['target'] != index]
        loops = [t for t in outgoing if t['target'] == index]
        local = {**env, register: integer(facts['encoding'])} if register else env
        # Ignore reset-only control terms under the documented reset assumption.
        usable = [t for t in outgoing if _matches(t['pattern'], controls, netlist, local) is not False]
        if (usable and all(t['target'] != index for t in usable)
                and len({t['target'] for t in usable}) == 1
                and any(_matches(t['pattern'], controls, netlist, local) is True for t in usable)):
            facts.update(dwell=1, classification='exact', inferred=False)
            continue
        dependencies = set()
        for t in usable:
            for bit, signal in zip(reversed(t['pattern']), controls):
                if bit in '01':
                    dependencies |= netlist.dependencies([signal], env=local)
        dependencies -= set(env) | {register}
        candidates = dependencies & netlist.registers.keys()
        inferred = None
        if len(candidates) == 1 and register:
            inferred = _counter_dwell(machine, index, next(iter(candidates)), controls, netlist, register, env)
        if inferred:
            facts.update(inferred)
        elif dependencies & port_inputs and loops:
            inputs = sorted(dependencies & port_inputs)
            facts.update(dwell='waits', classification='waits-on-input', inferred=False,
                         on=', '.join(inputs), unbounded=True)
        else:
            facts.update(dwell='unknown', inferred=False,
                         reason='state-local dwell not established' if exits else 'no exit transition')
    reached = {machine['reset_state']} if machine['reset_state'] is not None else set()
    while True:
        expanded = reached | {t['target'] for t in machine['transitions'] if t['source'] in reached}
        if expanded == reached:
            break
        reached = expanded
    if machine['reset_state'] is not None:
        for index in sorted(set(machine['states']) - reached):
            machine['warnings'].append(f'unreachable state: {labels.get(index, index)}')
    if register:
        encodings = {integer(facts['encoding']) for facts in machine['states'].values()}
        for key, value in raw.get('netnames', {}).get(register, {}).get('attributes', {}).items():
            if key.startswith('enum_value_'):
                code = integer(key[len('enum_value_'):])
                if code is not None and code not in encodings:
                    machine['warnings'].append(
                        f'declared encoding absent from extracted FSM (unused or unreachable): {value}')
    for name, port in raw.get('ports', {}).items():
        if port['direction'] != 'output':
            continue
        direct_register = netlist.leaves.get(tuple(port['bits']))
        if direct_register in netlist.registers:
            output_bits = netlist.registers[direct_register]['connections']['D']
            dependencies = netlist.dependencies(output_bits)
            kind, latency = 'registered', 1
        else:
            output_bits = port['bits']
            dependencies = netlist.dependencies(output_bits)
            kind, latency = ('mealy' if dependencies & port_inputs else 'moore'), 0
        if register not in dependencies:
            continue
        machine['outputs'][name] = dict(type=kind, clocks=latency,
                                        depends_on=sorted(dependencies), expression=netlist.describe(output_bits))
        if kind == 'registered':
            output_cell = netlist.registers[direct_register]
            fsm_clock = cell['connections'].get('CLK')
            same_clock = (fsm_clock is not None and output_cell['connections'].get('CLK') == fsm_clock
                          and integer(output_cell.get('parameters', {}).get('CLK_POLARITY', '1'))
                          == integer(cell.get('parameters', {}).get('CLK_POLARITY', '1')))
            if direct_register in dependencies or not same_clock:
                machine['outputs'][name].update(clocks=None,
                    reason='registered output event timing unavailable: enable/feedback or clock boundary')
                continue
        # An event must be false with the external qualifiers deasserted, and
        # true in exactly one state with them asserted. Retain ambiguous cases.
        active = []
        qualifiers = dependencies & port_inputs - set(env)
        for index, facts in machine['states'].items():
            local = {**env, **{p: 1 for p in qualifiers}, register: integer(facts['encoding'])}
            if netlist.value(output_bits, local) == 1:
                active.append(index)
        if len(active) == 1:
            _event_timing(machine, active[0], name, latency, controls, netlist, env, register, port_inputs)
        else:
            machine['outputs'][name]['event_timing_reason'] = 'no unique active output state established'
    grouped = {}
    for timing in machine['timing']:
        key = (timing['source'], timing['target'])
        if key not in grouped:
            grouped[key] = timing
        elif grouped[key] != timing:
            grouped[key] = dict(source=key[0], target=key[1], clocks=None,
                               reason='event timing unavailable: differing event-entry transitions')
    machine['timing'] = list(grouped.values())
    # Preserve encoding and all transition cubes; change only human state labels.
    machine['states'] = {labels.get(i, i): {**facts, 'name_available': labels.get(i, i) != i}
                         for i, facts in machine['states'].items()}
    machine['reset_state'] = labels.get(machine['reset_state'], machine['reset_state'])
    for t in machine['transitions'] + machine['display_transitions']:
        t['source'], t['target'] = labels.get(t['source'], t['source']), labels.get(t['target'], t['target'])
    return machine


def _event_timing(machine, target, output, latency, controls, netlist, env, register, port_inputs):
    reset = machine['reset_state']
    if reset is None or register is None:
        return
    def feasible(t):
        local = {**env, register: integer(machine['states'][t['source']]['encoding'])}
        return _matches(t['pattern'], controls, netlist, local) is not False

    starts = [t for t in machine['transitions'] if t['source'] == reset
              and t['target'] != reset and feasible(t)]
    for start in starts:
        deps = set()
        for bit, signal in zip(reversed(start['pattern']), controls):
            if bit in '01':
                deps |= netlist.dependencies([signal], env={**env,
                    register: integer(machine['states'][reset]['encoding'])})
        events = deps & port_inputs - set(env)
        if len(events) != 1:
            continue
        routes = []
        pending = [(start['target'], [], {reset})]
        incomplete = False
        while pending:
            state, route, seen = pending.pop()
            if state == target:
                routes.append(route + [state])
                continue
            if state in seen or len(routes) + len(pending) > 128:
                incomplete = True
                break
            exits = {t['target'] for t in machine['transitions'] if t['source'] == state
                     and t['target'] != state and feasible(t)}
            for dest in sorted(exits):
                pending.append((dest, route + [state], seen | {state}))
        formulas = set()
        for route in routes:
            clocks, waits, counters, inferred = 1 + latency, [], [], False
            for state in route:
                facts = machine['states'][state]
                if state == target and facts.get('dwell') != 'waits':
                    continue
                if isinstance(facts.get('dwell'), int):
                    clocks += facts['dwell']
                    inferred |= facts.get('inferred', False)
                elif facts.get('dwell') == 'waits':
                    waits.append(facts['on'])
                elif facts.get('dwell') == 'N + 1' and facts.get('inferred'):
                    clocks += 1
                    counters.append(facts['symbolic_terms']['N'])
                    inferred = True
                else:
                    incomplete = True
            formulas.add((clocks, tuple(waits), tuple(counters), inferred))
        source = next(iter(events))
        if incomplete or len(formulas) != 1:
            machine['timing'].append(dict(source=source, target=output, clocks=None,
                reason='event timing unavailable: ambiguous, cyclic or unresolved FSM route'))
            continue
        clocks, waits, counters, inferred = next(iter(formulas))
        symbols = ['w' if len(waits) == 1 else f'w{i+1}' for i in range(len(waits))]
        count_symbols = ['N' if len(counters) == 1 else f'N{i+1}' for i in range(len(counters))]
        machine['timing'].append(dict(source=source, target=output,
            clocks=' + '.join([str(clocks)] + count_symbols + symbols), fixed_clocks=clocks,
            symbolic_terms={**{symbol: f'clocks waiting for {signal}' for symbol, signal in zip(symbols, waits)},
                            **dict(zip(count_symbols, counters))},
            inferred=inferred, convention='from accepted event edge; waits count extra clocks; reset deasserted'))


def analyze_fsm(elaboration, *, work_dir=Path('.rtlviz/fsm'), yosys='yosys', timeout=60):
    """Run allowed FSM passes on a SEPARATE copy; never overwrite input JSON."""
    root = Path(work_dir).resolve()
    root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='fsm-', dir=root) as directory:
        work = Path(directory)
        before, after = work / 'controls.json', work / 'fsm.json'
        script = work / 'fsm.ys'
        # The frontend's opt_dff may already have emitted $sdff/$dffe. Unmap
        # those in this worker only, so fsm_detect sees its supported DFF form.
        script.write_text(f'read_json {quote(elaboration.netlist.resolve())}\n'
                          f'dffunmap\nopt -nosdff -nodffe\nwrite_json {quote(before)}\n'
                          f'fsm_detect\nfsm_extract\nfsm_info\nwrite_json {quote(after)}\n', encoding='utf-8')
        process = run([yosys, '-Q', '-T', '-s', str(script)], timeout)
        log = process.stdout + process.stderr
        capture = root / elaboration.revision
        capture.mkdir(parents=True, exist_ok=True)
        # Preserve exact streams and both number namespaces before temporary
        # cleanup, including on a tool failure. All publication is atomic.
        (work / 'fsm_info.stdout.log').write_text(process.stdout, encoding='utf-8')
        (work / 'fsm_info.stderr.log').write_text(process.stderr, encoding='utf-8')
        artifacts = {}
        for path in (work / 'fsm_info.stdout.log', work / 'fsm_info.stderr.log', script, before, after):
            if path.exists():
                target = capture / path.name
                os.replace(path, target)
                artifacts[path.name] = str(target)
        before, after = capture / before.name, capture / after.name
        if process.returncode or 'fsm.json' not in artifacts:
            raise FrontendError('FSM extraction failed: ' + log[-12000:])
        raw = json.loads(before.read_text())['modules']
        original = json.loads(elaboration.netlist.read_text())['modules']
        extracted = json.loads(after.read_text())['modules']
        information = parse_fsm_info(log)
        defaults, syntax_error = [], None
        recipe = {}
        metadata_path = elaboration.netlist.with_suffix('.metadata.json')
        if metadata_path.exists():
            recipe = json.loads(metadata_path.read_text()).get('recipe', {})
            if recipe.get('files'):
                try:
                    from .fsm_source import case_defaults
                    defaults = case_defaults(recipe['files'], include_dirs=recipe.get('include_dirs', []),
                                             defines=recipe.get('defines', {}))
                except (RuntimeError, AttributeError, TypeError) as exc:
                    syntax_error = str(exc)
        modules = {}
        for key, module in sorted(raw.items()):
            result = dict(machines=[], counters=[], warnings=[])
            for name, cell in sorted(extracted[key].get('cells', {}).items()):
                if cell['type'] != '$fsm':
                    continue
                matches = [m for m in information if m['module'] == key and m['name'] == name]
                machine = matches[0] if len(matches) == 1 else _from_cell(name, key, cell)
                if (len(machine['states']) != integer(cell['parameters']['STATE_NUM']) or
                        len(machine['transitions']) != integer(cell['parameters']['TRANS_NUM'])):
                    raise ValueError('fsm_info counts disagree with extracted $fsm cell')
                mapped_cell = remap_fsm_controls(cell, module, extracted[key])
                enums = {}
                # Parameterizations are distinct declarations in Yosys; only
                # attempt a top identity we can bind with the recorded recipe.
                enum_error = None
                if recipe.get('files') and key == recipe.get('top'):
                    try:
                        from .fsm_source import enum_labels
                        enums = enum_labels(recipe['files'], top=recipe['top'],
                            include_dirs=recipe.get('include_dirs', []), defines=recipe.get('defines', {}),
                            params=recipe.get('params', {}))
                    except (RuntimeError, AttributeError, TypeError) as exc:
                        enum_error = str(exc)
                result['machines'].append(_enrich(machine, mapped_cell, module, original.get(key), enums))
                if enum_error and machine['state_names_provenance'].startswith('unavailable'):
                    machine['warnings'].append('enum-name diagnostic unavailable: ' + enum_error)
                machine['source'] = cell.get('attributes', {}).get('src')
                base_name = module.get('attributes', {}).get('hdlname', key).split()[-1]
                cases = [has_default for owner, expression, has_default in defaults
                         if owner == base_name and expression == machine['state_register']]
                if cases:
                    if not all(cases):
                        machine['warnings'].append('missing default branch in state case')
                else:
                    machine['warnings'].append('default-branch diagnostic unavailable: ' +
                        (syntax_error or 'no matching state case syntax in frontend recipe'))
            netlist = ControlNetlist(module)
            fsm_registers = {m['state_register'] for m in result['machines']}
            for name in sorted(netlist.registers):
                if name not in fsm_registers and netlist.arithmetic_update(name):
                    result['counters'].append(dict(name=name, classification='counter',
                        reason='arithmetic register update; not an extracted FSM'))
            result['warnings'] += [f'{c["name"]}: arithmetic update reported as counter, not FSM'
                                   for c in result['counters']]
            modules[key] = result
        report = dict(status='ok', based_on_revision=elaboration.revision,
                      frontend=elaboration.frontend, requested_frontend=elaboration.requested_frontend,
                      fallback_reason=elaboration.fallback_reason, modules=modules,
                      assumptions=['reset deasserted'], rtl_fsm='unavailable in v1')
        report['artifacts'] = artifacts
        artifacts['analysis.json'] = str(capture / 'analysis.json')
    # Split children are analyzed independently and never connected through a stub.
    if elaboration.split_results:
        from .frontend import Elaboration, digest
        for record in elaboration.split_results:
            child = Elaboration(Path(record['netlist']), record.get('revision', elaboration.revision),
                                False, record['frontend'], elaboration.log, elaboration.requested_frontend)
            child_report = analyze_fsm(child, work_dir=root, yosys=yosys, timeout=timeout)
            child_module = child_report['modules'].get(record['module'])
            if child_module:
                prefix = '$split$' + digest([record['module'], record['parameters']])[:20] + '\\'
                for key, value in child_report['modules'].items():
                    modules[prefix + key] = value
        report['provenance'] = 'design-in-parts'
        report['split_results'] = elaboration.split_results
    with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', newline='\n',
                                     dir=capture, prefix='analysis-', delete=False) as staged:
        staged.write(json.dumps(report, indent=2) + '\n')
    os.replace(staged.name, capture / 'analysis.json')
    return report


def render_fsm(result):
    """Render only optional FSM facts. Mermaid IDs never contain RTL text."""
    from .render import escape
    machines = result.get('machines', [])
    if not machines and not result.get('counters'):
        return ''
    lines = ['## FSM analysis', '', 'Dedicated FSM timing; reset deasserted. `*` means inferred.', '']
    safe = lambda text: str(text).replace('&', '&amp;').replace('"', '&quot;').replace('<', '&lt;').replace('>', '&gt;').replace('\n', ' ').replace('\r', ' ').replace(':', '&#58;')
    for machine in machines:
        heading = (f'State machine: {machine["signal"]}' if machine.get('signal')
                   else machine['name'])
        lines += ['### ' + escape(heading), '',
                  'State names: ' + escape(machine.get('state_names_provenance', 'not recorded')) + '.', '',
                  '```mermaid', 'stateDiagram-v2',
                  '    classDef fixed fill:#e2f3e8,stroke:#287346',
                  '    classDef waiting fill:#fff0cb,stroke:#987018']
        ids = {name: f's{i}' for i, name in enumerate(machine['states'])}
        for name, facts in machine['states'].items():
            dwell = facts.get('dwell', 'unknown')
            if dwell == 'waits':
                label = f'waits for {facts.get("on", "input")}'
            elif dwell == 1:
                label = '1 clock'
            else:
                label = f'{dwell} clocks'
            if facts.get('symbolic_terms'):
                label += ' (' + ', '.join(f'{k} = {v}' for k, v in facts['symbolic_terms'].items()) + ')'
            if facts.get('inferred'):
                label += '*'
            style = 'waiting' if dwell in ('waits', 'unknown') else 'fixed'
            title = name if facts.get('name_available', True) else f'encoding {facts.get("encoding", "unavailable")}'
            lines.append(f'    state "{safe(title)}: {safe(label)}" as {ids[name]}')
            lines.append(f'    class {ids[name]} {style}')
        if machine['reset_state'] in ids:
            lines.append(f'    [*] --> {ids[machine["reset_state"]]}')
        edges = machine.get('display_transitions')
        for t in (machine['transitions'] if edges is None else edges):
            if t['condition'] == 'always':
                lines.append(f'    {ids[t["source"]]} --> {ids[t["target"]]}')
            else:
                lines.append(f'    {ids[t["source"]]} --> {ids[t["target"]]}: {safe(t["condition"])}')
        lines += ['```', '']
        if machine['reset_state'] in ids:
            lines.append(f'- Reset: rst returns to {escape(machine["reset_state"])} from any state '
                         '(reset edges omitted; diagram assumes reset deasserted).')
        for timing in machine.get('timing', []):
            text = timing['clocks'] or timing.get('reason', 'unavailable')
            text += '*' if timing.get('inferred') else ''
            terms = '; '.join(f'{k} = {v}' for k, v in timing.get('symbolic_terms', {}).items())
            lines.append(f'- {escape(timing["source"])} → {escape(timing["target"])}: {escape(text)}' +
                         (f' ({escape(terms)})' if terms else ''))
        for name, facts in sorted(machine.get('outputs', {}).items()):
            delay = (f'+{facts["clocks"]} clock(s)' if facts.get('clocks') is not None
                     else facts.get('reason', 'event timing unavailable'))
            lines.append(f'- {escape(name)}: {escape(facts["type"])}; {escape(delay)}.')
        lines += ['- Warning: ' + escape(warning) for warning in machine.get('warnings', [])]
        lines.append('')
    lines += ['- ' + escape(warning) for warning in result.get('warnings', [])]
    return '\n'.join(lines)
