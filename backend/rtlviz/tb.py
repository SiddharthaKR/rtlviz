"""Phase 11 `rtlviz tb`: SystemVerilog or cocotb testbench skeletons.

Facts come from the elaborated IR and P5a register analysis only:
- clock ports: ports resolved as register clock sources (buffers/inverters traced);
- reset polarity: reset pins of inventoried registers traced to module ports,
  including child-instance registers through exact instance connections;
- LATENCY: emitted only when the result is fresh, analysis completed, the output
  is aligned, and every reaching pair is exact, ungated, single-domain, without
  unmodeled routes and without provisional flags. Otherwise a per-input delay
  table explains why it is withheld.

The skeleton is regenerated freely. The SV stimulus include and the marked
cocotb stimulus section are created once and never overwritten.
"""

from collections import defaultdict
from pathlib import Path
import re

from .graph import ClockResolver, absorbed_mux_gates, module_record
from .inst import declarations, instance_text, port_comment
from .skeleton import SkeletonRefusal, header_lines, identifier

DEFAULT_PERIOD_NS = 10.0
RESET_CYCLES = 5
TIMESCALE = '1ns/1ps'
STIMULUS_BEGIN = '# --- RTLVIZ STIMULUS BEGIN (created once; preserved across regeneration) ---'
STIMULUS_END = '# --- RTLVIZ STIMULUS END ---'
REGISTER_HELPERS = 'register helpers (write_reg/read_reg): unavailable until register maps (Phase 8)'
PROVISIONAL_FLAGS = ('delays_provisional', 'kind_provisional', 'analysis_incomplete', 'alignment_provisional')


# ----------------------------------------------------------------------------
# Clock and reset facts


def bit_index(port, position):
    if port['width'] == 1 and port['left'] == port['right'] == 0:
        return None
    return port['right'] + position if port['left'] >= port['right'] else port['right'] - position


def bit_label(port, position):
    index = bit_index(port, position)
    return port['name'] if index is None else f'{port["name"]}[{index}]'


def sv_target(bit):
    port = identifier(bit['port'])
    return port if bit['index'] is None else f'{port}[{bit["index"]}]'


def clock_ports(analysis, record, facts):
    """Clock ports with their active edges, from P5a clock resolution."""
    ports = {p['name']: p for p in facts['ports']}
    if analysis is not None:
        names = set(analysis['symbolic_clock_ports'])
        provenance = analysis.get('clock_provenance', {}).values()
    else:
        resolver = ClockResolver(record)
        provenance = []
        for reg in record['registers']:
            bits = record['cells'][reg['id']]['connections'].get('CLK', [])
            provenance.append(dict(resolved=resolver.resolve(bits, reg['edge'])))
        names = set(resolver.used_ports)
    edges = defaultdict(set)
    for item in provenance:
        resolved = item.get('resolved') or {}
        source = re.sub(r'\[\d+\]$', '', str(resolved.get('source', '')))
        if resolved.get('edge'):
            edges[source].add(resolved['edge'])
    result = []
    for port in facts['ports']:
        if port['name'] in names and port['direction'] == 'input':
            result.append(dict(name=port['name'], width=port['width'],
                               edges=sorted(edges.get(port['name'], set())),
                               wait_edge='posedge' if 'pos' in edges.get(port['name'], {'pos'}) else 'negedge'))
    return result, sorted(names - set(ports))


TRANSPARENT = {'$buf', '$_BUF_', '$pos', '$reduce_or', '$reduce_and', '$reduce_bool'}
INVERTING = {'$not', '$_NOT_', '$logic_not'}


def reset_evidence(design, key, memo=None):
    """Map (port, bit position) -> {active level: [register descriptions]}."""
    memo = {} if memo is None else memo
    if key in memo:
        return memo[key]
    memo[key] = {}
    record = module_record(design['modules'][key])
    drivers = {}
    for cell in record.get('cells', {}).values():
        for pin, direction in cell.get('directions', {}).items():
            if direction == 'output':
                for bit in cell['connections'].get(pin, []):
                    drivers[bit] = cell
    port_bits = {}
    for port in record['ports']:
        if port['direction'] == 'input':
            for position, bit in enumerate(port['bits']):
                if not isinstance(bit, str):
                    port_bits[bit] = (port['name'], position)

    def trace(bit, inverted=False, depth=0):
        if bit in port_bits:
            return port_bits[bit], inverted
        cell = drivers.get(bit)
        if cell is None or depth > 32:
            return None
        kind, c = cell['type'], cell['connections']
        a, b = c.get('A', []), c.get('B', [])
        if kind in INVERTING and len(a) == 1:
            return trace(a[0], not inverted, depth + 1)
        if kind in TRANSPARENT and len(a) == 1:
            return trace(a[0], inverted, depth + 1)
        if kind in {'$eq', '$ne', '$eqx', '$nex'} and len(a) == 1 and len(b) == 1:
            constant, signal = (a[0], b[0]) if isinstance(a[0], str) else (b[0], a[0])
            if constant in ('0', '1') and not isinstance(signal, str):
                flip = (constant == '0') != (kind in {'$ne', '$nex'})
                return trace(signal, inverted != flip, depth + 1)
        return None

    evidence = defaultdict(lambda: defaultdict(list))
    absorbed = absorbed_mux_gates(record)
    for reg in record['registers']:
        if reg['reset_kind'] == 'none' or reg['reset_active'] is None or reg['id'] in absorbed:
            continue
        pin = 'ARST' if reg['reset_kind'] == 'async' else 'SRST'
        bits = record['cells'].get(reg['id'], {}).get('connections', {}).get(pin, [])
        traced = trace(bits[0]) if len(bits) == 1 and not isinstance(bits[0], str) else None
        if traced is None:
            continue  # a derived reset (e.g. combined resets) is not port evidence
        (port, position), inverted = traced
        evidence[port, position][reg['reset_active'] ^ int(inverted)].append(
            f'{reg["q"]} ({reg["reset_kind"]})')
    for instance in record.get('instances', []):
        if instance.get('blackbox') or instance['module'] not in design['modules']:
            continue
        child = reset_evidence(design, instance['module'], memo)
        for (port, position), levels in child.items():
            bits = instance['connections'].get(port, [])
            if position >= len(bits) or isinstance(bits[position], str):
                continue
            traced = trace(bits[position])
            if traced is None:
                continue
            (parent_port, parent_position), inverted = traced
            for level, registers in levels.items():
                evidence[parent_port, parent_position][level ^ int(inverted)].extend(
                    f'{instance["name"]}.{r}' for r in registers)
    memo[key] = {k: dict(v) for k, v in evidence.items()}
    return memo[key]


def reset_ports(design, module, analysis, facts, clocks):
    ports = {p['name']: p for p in facts['ports']}
    evidence = reset_evidence(design, module)
    clock_names = {c['name'] for c in clocks}
    resets = {}
    for (name, position), levels in sorted(evidence.items()):
        if name in clock_names:
            continue
        port = ports[name]
        entry = resets.setdefault(name, dict(name=name, bits=[]))
        registers = sorted(r for rs in levels.values() for r in rs)
        bit = dict(target=bit_label(port, position), port=name, index=bit_index(port, position),
                   registers=len(registers), examples=registers[:3])
        if len(levels) == 1:
            bit['active'] = next(iter(levels))
        else:
            bit.update(active=None, reason='conflicting reset polarities across registers: ' +
                       ', '.join(f'active-{"high" if l else "low"} {len(r)}' for l, r in sorted(levels.items())))
        entry['bits'].append(bit)
    for name in (analysis or {}).get('symbolic_reset_ports', []):
        if name not in resets and name not in clock_names and name in ports:
            resets[name] = dict(name=name, bits=[dict(target=name, port=name, index=None, active=None,
                                                      registers=0, examples=[],
                                                      reason='reset port without traceable register polarity')])
    return [resets[p['name']] for p in facts['ports'] if p['name'] in resets]


# ----------------------------------------------------------------------------
# Timing facts and LATENCY eligibility


def fmt_set(values):
    return '{' + ','.join(map(str, values)) + '}'


def pair_text(source, output, pair):
    kind = pair['kind']
    if kind in ('exact', 'multi'):
        text = f'{kind} {fmt_set(pair["delays"])}'
    elif kind == 'conditional':
        delays = pair['delays'] or []
        text = f'conditional {fmt_set(delays)}'
        if delays:
            text += f' (min {min(delays)} clk is a lower bound)'
    elif kind == 'recurrent':
        text = f'recurrent: first influence {pair["first_influence"]} clk, unbounded history'
        if pair.get('acyclic_delays'):
            text += f'; acyclic {fmt_set(pair["acyclic_delays"])}'
    elif kind == 'none_feasible':
        text = 'none_feasible: ' + (pair.get('reason') or 'all routes excluded')
    else:
        text = f'{kind}: {pair.get("reason")}'
    if pair.get('enables'):
        text += '; enables: ' + ', '.join(pair['enables'])
    if pair.get('gates'):
        text += '; gated by: ' + ', '.join(pair['gates']) + ' (condition timing not analyzed)'
    for line in pair.get('required_text', []):
        text += '; ' + line
    notes = [e for route in pair.get('excluded_routes', []) for e in route.get('evidence', [])]
    notes += [e['evidence'] for e in pair.get('local_exclusions', []) if isinstance(e, dict) and e.get('evidence')]
    if notes:
        text += '; excluded by module-local constants: ' + '; '.join(sorted(set(notes)))
    return f'{source} -> {output}: {text}'


def latency_constant_name(output, single):
    return 'LATENCY' if single else 'LATENCY_' + re.sub(r'[^A-Za-z0-9_]', '_', output)


def timing_facts(analysis, analysis_error, facts, *, stale):
    outputs = [p['name'] for p in facts['ports'] if p['direction'] in ('output', 'inout')]
    single = len(outputs) == 1
    result = []
    for output in outputs:
        pairs = [] if analysis is None else [
            (key.split('->', 1)[0], pair) for key, pair in sorted(analysis['pairs'].items())
            if key.split('->', 1)[1] == output]
        align = None if analysis is None else analysis['outputs'].get(output)
        reasons = []
        if stale:
            reasons.append('stale facts: LATENCY is never emitted from a stale result (--allow-stale does not authorize it)')
        if analysis is None:
            reasons.append(f'register analysis unavailable: {analysis_error}')
        elif not pairs:
            reasons.append('no input port reaches this output')
        else:
            state = (align or {}).get('alignment', 'unavailable')
            if state != 'aligned':
                detail = (align or {}).get('reason')
                reasons.append(f'output alignment is {state}' + (f' (reason: {detail})' if detail else ''))
            if (align or {}).get('alignment_provisional') or any(p.get(f) for _, p in pairs for f in PROVISIONAL_FLAGS):
                reasons.append('analysis, kind, delays or alignment is provisional')
            for source, pair in pairs:
                label = f'{source} -> {output}'
                if pair['unmodeled_routes']:
                    vias = sorted({r['via'] for r in pair['unmodeled_routes']})
                    modeled = pair.get('modeled_delays')
                    reasons.append(f'{label}: unmodeled routes ({", ".join(vias)}); modeled routes: '
                                   f'{fmt_set(modeled) + " clk" if modeled else "none"}; overall timing is '
                                   'withheld and a known bypass does not justify a constant')
                if pair['kind'] != 'exact':
                    reasons.append(f'{label}: kind {pair["kind"]} (LATENCY requires exact)')
                if pair.get('gated') or pair.get('gates'):
                    reasons.append(f'{label}: gated (see table); stage-indexed path conditions are not '
                                   'computed, so the conditions that must hold during a check cannot be listed')
                if pair.get('fsm_gated'):
                    reasons.append(f'{label}: FSM-gated path')
                if not pair.get('overall_clock_claim', False) or len(pair.get('domains', [])) > 1:
                    reasons.append(f'{label}: no single-domain overall clock claim')
        delays = sorted({d for _, p in pairs for d in (p.get('delays') or [])})
        latency = delays[0] if not reasons and len(delays) == 1 else None
        if latency is None and not reasons:
            reasons.append('reaching pairs do not share one delay')
        domain = None
        if latency is not None:
            domains = {(d['source'], d['edge']) for _, p in pairs for d in p['domains']}
            domain = ', '.join(f'{s}:{e}' for s, e in sorted(domains))
        result.append(dict(output=output, alignment=(align or {}).get('alignment'),
                           latency=latency, constant=latency_constant_name(output, single),
                           domain=domain, withheld_reasons=reasons if latency is None else [],
                           table=[pair_text(s, output, p) for s, p in pairs]))
    return result


def timing_comment_lines(timing, comment, *, analysis):
    lines = [f'{comment} Timing facts (rtlviz register analysis). All timing assumes reset is deasserted.',
             f'{comment} Delay sets count register stages per input; they do not guarantee delivery.']
    if analysis is not None:
        lines.append(f'{comment} Gate names are unindexed: '
                     f'{analysis.get("condition_timing_label", "condition timing not analyzed")}.')
    for entry in timing:
        lines.append(f'{comment}')
        if entry['latency'] is not None:
            lines.append(f'{comment} Output {entry["output"]}: {entry["constant"]} = {entry["latency"]} clk '
                         f'(aligned; every reaching pair exact, ungated, no unmodeled routes; domain {entry["domain"]}).')
            lines.append(f'{comment}   Path conditions that must hold during the check: none (no gated path).')
            lines.append(f'{comment}   The constant does not imply guaranteed delivery.')
        else:
            lines.append(f'{comment} Output {entry["output"]}: LATENCY withheld because:')
            lines += [f'{comment}   - {reason}' for reason in entry['withheld_reasons']]
        if entry['table']:
            lines.append(f'{comment}   Per-input delay table:')
            lines += [f'{comment}     {row}' for row in entry['table']]
    return lines


# ----------------------------------------------------------------------------
# Rendering


def period_ns(config, name):
    spec = (config.get('clocks') or {}).get(name)
    return float(spec['period_ns']) if spec else DEFAULT_PERIOD_NS


def real_literal(value):
    text = repr(float(value))
    return text if ('.' in text or 'e' in text) else text + '.0'


def reset_assignments(resets, asserted, indent):
    lines = []
    for reset in resets:
        for bit in reset['bits']:
            if bit['active'] is None:
                continue
            value = bit['active'] if asserted else 1 - bit['active']
            lines.append(f"{indent}{sv_target(bit)} = 1'b{value};")
    return lines


def render_sv(name, facts, fresh, base, clocks, resets, timing, analysis, config):
    tb = f'tb_{name}'
    instance = 'dut' if 'dut' not in {p['name'] for p in facts['ports']} else 'rtlviz_dut'
    lines = header_lines('tb --style sv', name, fresh, base['label'])
    lines += [f'// Stimulus lives in {tb}_stimulus.svh (created once, never overwritten).',
              f'`timescale {TIMESCALE}', '', f'module {tb};']
    lines.append('    // Clock periods: rtlviz.yaml clocks.<port>.period_ns (default 10 ns).')
    for clock in clocks:
        lines.append(f'    localparam real PERIOD_NS_{clock["name"]} = {real_literal(period_ns(config, clock["name"]))};')
    lines.append(f'    localparam int RESET_CYCLES = {RESET_CYCLES};')
    eligible = [t for t in timing if t['latency'] is not None]
    if eligible:
        lines.append('    /* verilator lint_off UNUSEDPARAM */')
        for entry in eligible:
            lines.append(f'    localparam int {entry["constant"]} = {entry["latency"]};  // see timing facts below')
        lines.append('    /* verilator lint_on UNUSEDPARAM */')
    lines += ['', '    // DUT signals: exact port ranges and signedness from the elaborated IR.',
              '    // Outputs stay unread until the stimulus checks them.',
              '    /* verilator lint_off UNUSEDSIGNAL */']
    lines += declarations(facts, 'logic', indent='    ')
    lines.append('    /* verilator lint_on UNUSEDSIGNAL */')
    lines += ['', '    // Device under test: every parameter at its elaborated value.']
    lines += instance_text(facts, instance, indent='    ')
    lines += ['', '    // Clock generators: one per clock port.']
    for clock in clocks:
        if clock['width'] != 1:
            lines.append(f'    // {clock["name"]}: multi-bit clock port; drive its bits in the stimulus.')
            continue
        port = identifier(clock['name'])
        lines.append('    initial begin')
        lines.append(f"        {port} = 1'b0;")
        lines.append(f'        forever #(PERIOD_NS_{clock["name"]} / 2.0) {port} = ~{port};')
        lines.append('    end')
    if not clocks:
        lines.append('    // No clock port drives a register in this module.')
    if not [c for c in clocks if c['width'] == 1]:
        lines.append('    initial #0;  // marks this port-less module as a testbench for the rtlviz index')
    lines += ['', '    // Reset sequence: polarity found by register analysis.']
    for reset in resets:
        for bit in reset['bits']:
            if bit['active'] is None:
                lines.append(f'    // {bit["target"]}: not driven by rtlviz_reset ({bit["reason"]}).')
            else:
                lines.append(f'    // {bit["target"]}: active-{"high" if bit["active"] else "low"}; '
                             f'{bit["registers"]} register reset(s), e.g. {", ".join(bit["examples"])}.')
    if not resets:
        lines.append('    // No reset port found by register analysis.')
    lines.append('    task automatic rtlviz_reset();')
    lines += reset_assignments(resets, True, '        ')
    single = [c for c in clocks if c['width'] == 1]
    if not single:
        lines.append(f'        #({RESET_CYCLES} * {real_literal(DEFAULT_PERIOD_NS)});')
    elif len(single) == 1:
        lines.append(f'        repeat (RESET_CYCLES) @({single[0]["wait_edge"]} {identifier(single[0]["name"])});')
    else:
        lines.append('        fork')
        for clock in single:
            lines.append(f'            repeat (RESET_CYCLES) @({clock["wait_edge"]} {identifier(clock["name"])});')
        lines.append('        join')
    lines += reset_assignments(resets, False, '        ')
    lines.append('    endtask')
    lines += ['', '    // Waveform dump.', '    initial begin', f'        $dumpfile("{tb}.vcd");',
              f'        $dumpvars(0, {tb});', '    end', '']
    lines += timing_comment_lines(timing, '    //', analysis=analysis)
    lines += ['', f'    // {REGISTER_HELPERS}.', '', '    // Stimulus (the only part an LLM or user writes).',
              f'    `include "{tb}_stimulus.svh"', '', 'endmodule']
    return '\n'.join(lines) + '\n'


def render_sv_stimulus(name, facts, clocks, resets):
    tb = f'tb_{name}'
    controlled = {c['name'] for c in clocks} | {r['name'] for r in resets}
    lines = [f'// {tb}_stimulus.svh: stimulus for {tb}.',
             '// Created once by rtlviz tb and never overwritten; edit freely.',
             '// Available: rtlviz_reset() task, RESET_CYCLES, PERIOD_NS_<clock> and the DUT signals.',
             'initial begin']
    for port in facts['ports']:
        if port['direction'] == 'input' and port['name'] not in controlled:
            lines.append(f"    {identifier(port['name'])} = '0;")
        elif port['direction'] == 'inout':
            lines.append(f'    // {port["name"]}: inout net; drive it through a tristate assignment.')
    for reset in resets:
        for bit in reset['bits']:
            if bit['active'] is None:
                lines.append(f'    // {bit["target"]}: reset polarity unavailable; drive it explicitly.')
    lines.append('    rtlviz_reset();')
    single = [c for c in clocks if c['width'] == 1]
    if single:
        lines.append(f'    repeat (10) @({single[0]["wait_edge"]} {identifier(single[0]["name"])});')
    else:
        lines.append(f'    #({10 * DEFAULT_PERIOD_NS});')
    lines += ['    $finish;', 'end']
    return '\n'.join(lines) + '\n'


def py_name(name):
    return re.sub(r'[^A-Za-z0-9_]', '_', name).upper()


def python_value(parameter):
    text = parameter['literal']
    if re.fullmatch(r'-?\d+(\.\d+)?([eE][-+]?\d+)?', text):
        return text
    return repr(text[1:-1] if text.startswith('"') else text)


def render_cocotb(name, facts, fresh, base, clocks, resets, timing, analysis, config, stimulus):
    lines = ['"""cocotb testbench skeleton for ' + name + ' generated by rtlviz.',
             '',
             'The file is regenerated freely; only the section between the RTLVIZ',
             'STIMULUS markers is created once and preserved.',
             '"""']
    lines += header_lines('tb --style cocotb', name, fresh, base['label'], comment='#')
    lines += ['', 'import cocotb', 'from cocotb.clock import Clock',
              'from cocotb.triggers import ClockCycles, Timer', '',
              '# Elaborated parameter values (passed to the simulator by the Makefile).',
              'PARAMETERS = {']
    lines += [f'    {p["name"]!r}: {python_value(p)},' for p in facts['parameters']]
    lines += ['}', '', '# Port-width constants: exact widths and signedness from the elaborated IR.']
    for port in facts['ports']:
        lines.append(f'{py_name(port["name"])}_WIDTH = {port["width"]}  # {port_comment(port)}')
    lines += ['', 'PORTS = {']
    for port in facts['ports']:
        lines.append(f'    {port["name"]!r}: dict(direction={port["direction"]!r}, width={port["width"]}, '
                     f'signed={port["signed"]}, msb={port["left"]}, lsb={port["right"]}),')
    lines += ['}', '', '# Clock periods: rtlviz.yaml clocks.<port>.period_ns (default 10 ns).',
              'CLOCK_PERIODS_NS = {']
    lines += [f'    {c["name"]!r}: {real_literal(period_ns(config, c["name"]))},' for c in clocks if c['width'] == 1]
    lines += ['}', f'RESET_CYCLES = {RESET_CYCLES}', '']
    lines += timing_comment_lines(timing, '#', analysis=analysis)
    for entry in timing:
        if entry['latency'] is not None:
            lines.append(f'{entry["constant"]} = {entry["latency"]}')
    lines += ['', f'# {REGISTER_HELPERS}.', '']
    single = [c for c in clocks if c['width'] == 1]
    lines += ['', 'def start_clocks(dut):', '    """One clock generator per clock port."""']
    if single:
        for clock in single:
            lines.append(f'    cocotb.start_soon(Clock(dut.{clock["name"]}, CLOCK_PERIODS_NS[{clock["name"]!r}], "ns").start())')
    else:
        lines.append('    return None  # no clock port drives a register in this module')
    lines += ['', '', 'async def reset_dut(dut, cycles=RESET_CYCLES):',
              '    """Reset sequence; polarity found by register analysis."""']
    for reset in resets:
        for bit in reset['bits']:
            if bit['active'] is None:
                lines.append(f'    # {bit["target"]}: not driven ({bit["reason"]}).')
            else:
                lines.append(f'    # {bit["target"]}: active-{"high" if bit["active"] else "low"}; '
                             f'{bit["registers"]} register reset(s), e.g. {", ".join(bit["examples"])}.')
    assignments = []
    for reset in resets:
        for bit in reset['bits']:
            if bit['active'] is not None:
                assignments.append((reset['name'], bit))
    for asserted in (True, False):
        for port_name, bit in assignments:
            value = bit['active'] if asserted else 1 - bit['active']
            # cocotb indexes a handle by the declared HDL bit index.
            target = f'dut.{port_name}' + (f'[{bit["index"]}]' if bit['index'] is not None else '')
            lines.append(f'    {target}.value = {value}')
        if asserted:
            if single:
                lines += [f'    await ClockCycles(dut.{c["name"]}, cycles, rising={c["wait_edge"] == "posedge"})'
                          for c in single]
            else:
                lines.append(f'    await Timer(cycles * {real_literal(DEFAULT_PERIOD_NS)}, "ns")')
    lines += ['', '', '@cocotb.test()', f'async def test_{re.sub(r"[^A-Za-z0-9_]", "_", name)}(dut):',
              '    start_clocks(dut)', stimulus.rstrip('\n'), '']
    return '\n'.join(lines)


def default_cocotb_stimulus(facts, clocks, resets):
    controlled = {c['name'] for c in clocks} | {r['name'] for r in resets}
    lines = ['    ' + STIMULUS_BEGIN]
    for port in facts['ports']:
        if port['direction'] == 'input' and port['name'] not in controlled:
            lines.append(f'    dut.{port["name"]}.value = 0')
    lines.append('    await reset_dut(dut)')
    single = [c for c in clocks if c['width'] == 1]
    if single:
        lines.append(f'    await ClockCycles(dut.{single[0]["name"]}, 10)')
    else:
        lines.append('    await Timer(100, "ns")')
    lines.append('    ' + STIMULUS_END)
    return '\n'.join(lines) + '\n'


def preserved_stimulus(path):
    text = path.read_text(encoding='utf-8')
    begin, end = text.find(STIMULUS_BEGIN), text.find(STIMULUS_END)
    if begin < 0 or end < begin:
        raise SkeletonRefusal('stimulus_markers_missing',
                              f'{path}: existing test lacks RTLVIZ STIMULUS markers; refusing to overwrite it')
    start = text.rfind('\n', 0, begin) + 1
    finish = text.find('\n', end)
    return text[start:(len(text) if finish < 0 else finish)] + '\n'


def render_makefile(name, files, options, facts, simulator):
    test = f'test_{name}'
    lines = [f'# cocotb Makefile for {name}, generated by rtlviz tb --style cocotb (regenerated freely).',
             '# Usage: make SIM=icarus | make SIM=verilator', f'SIM ?= {simulator}',
             'TOPLEVEL_LANG ?= verilog']
    lines += [f'VERILOG_SOURCES += {Path(p).resolve()}' for p in files]
    lines += [f'TOPLEVEL = {name}', f'COCOTB_TOPLEVEL = {name}', f'MODULE = {test}',
              f'COCOTB_TEST_MODULES = {test}']
    for directory in options.get('include_dirs', []):
        lines.append(f'COMPILE_ARGS += -I{Path(directory).resolve()}')
    for key, value in sorted(options.get('defines', {}).items()):
        lines.append(f'COMPILE_ARGS += -D{key}={value}')
    lines.append('ifeq ($(SIM),icarus)')
    lines.append('COMPILE_ARGS += -g2012')
    lines.append('# Mirrors the rtlviz frontend: accept use-before-declaration (with a warning).')
    lines.append('COMPILE_ARGS += -gno-strict-declaration')
    lines += [f'COMPILE_ARGS += -P{name}.{p["name"]}={p["literal"]}' for p in facts['parameters']]
    lines.append('else ifeq ($(SIM),verilator)')
    lines += [f'EXTRA_ARGS += -G{p["name"]}={p["literal"]}' for p in facts['parameters']]
    lines.append('endif')
    lines.append('include $(shell cocotb-config --makefiles)/Makefile.sim')
    return '\n'.join(lines) + '\n'


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding='utf-8', newline='\n')
    return str(path.resolve())


def run_tb(args, *, design, module, facts, fresh, base, files, options, config):
    from .analysis.register_depth import Analyzer

    record = module_record(design['modules'][module])
    analysis, analysis_error = None, None
    try:
        analysis = Analyzer(design, timeout=args.analysis_timeout).analyze(module)
    except (TimeoutError, ValueError, KeyError) as exc:
        analysis_error = str(exc) or type(exc).__name__
    clocks, unmatched = clock_ports(analysis, record, facts)
    resets = reset_ports(design, module, analysis, facts, clocks)
    timing = timing_facts(analysis, analysis_error, facts, stale=fresh['stale'])
    port_names = {p['name'] for p in facts['ports']}
    reserved = {'RESET_CYCLES', 'rtlviz_reset', f'tb_{facts["name"]}'} | {f'PERIOD_NS_{c["name"]}' for c in clocks}
    reserved |= {t['constant'] for t in timing if t['latency'] is not None}
    if reserved & port_names:
        raise SkeletonRefusal('name_collision', 'port names collide with generated testbench names: ' +
                              ', '.join(sorted(reserved & port_names)))
    warnings = [f'clocks config names a non-clock port: {n}' for n in sorted(config.get('clocks') or {})
                if n not in {c['name'] for c in clocks}]
    if analysis_error:
        warnings.append('register analysis unavailable: ' + analysis_error)
    if options.get('missing_modules'):
        warnings.append('unresolved child modules elaborate as generated interfaces; a simulator needs their sources: '
                        + ', '.join(sorted(options['missing_modules'])))
    out = Path(args.out or 'tb')
    name = facts['name']
    written, created = {}, []
    if args.style == 'sv':
        written['skeleton'] = write(out / f'tb_{name}.sv',
                                    render_sv(name, facts, fresh, base, clocks, resets, timing, analysis, config))
        stimulus = out / f'tb_{name}_stimulus.svh'
        if not stimulus.exists():
            write(stimulus, render_sv_stimulus(name, facts, clocks, resets))
            created.append(str(stimulus.resolve()))
        written['stimulus'] = str(stimulus.resolve())
    else:
        test = out / f'test_{name}.py'
        if test.exists():
            section = preserved_stimulus(test)
        else:
            section = default_cocotb_stimulus(facts, clocks, resets)
            created.append(str(test.resolve()) + '#stimulus')
        written['test'] = write(test, render_cocotb(name, facts, fresh, base, clocks, resets, timing,
                                                    analysis, config, section))
        written['makefile'] = write(out / 'Makefile', render_makefile(name, files, options, facts, args.simulator))
    sources = [str(Path(p).resolve()) for p in files]
    commands = {}
    if args.style == 'sv':
        flags = [f'-I{Path(p).resolve()}' for p in options.get('include_dirs', [])]
        flags += [f'-D{k}={v}' for k, v in sorted(options.get('defines', {}).items())]
        tb_file, top = written['skeleton'], f'tb_{name}'
        commands = dict(
            verilator=['verilator', '--lint-only', '--timing', '--timescale', TIMESCALE, '--top-module', top,
                       f'-I{out.resolve()}', *flags, *sources, tb_file],
            iverilog=['iverilog', '-g2012', '-gno-strict-declaration', '-s', top, '-o', str(out.resolve() / f'{top}.vvp'),
                      f'-I{out.resolve()}', *flags, *sources, tb_file])
    return dict(style=args.style, files=written, stimulus_created=created, sources=sources, commands=commands,
                include_dirs=[str(Path(p).resolve()) for p in options.get('include_dirs', [])],
                defines=options.get('defines', {}),
                clocks=[dict(name=c['name'], period_ns=period_ns(config, c['name']), edges=c['edges'])
                        for c in clocks],
                resets=resets,
                latency={t['output']: t['latency'] for t in timing},
                latency_withheld={t['output']: t['withheld_reasons'] for t in timing if t['latency'] is None},
                analysis_status='ok' if analysis is not None else 'unavailable',
                register_helpers='unavailable: register maps (Phase 8) not implemented',
                warnings=warnings + [f'non-port clock source: {n}' for n in unmatched])
