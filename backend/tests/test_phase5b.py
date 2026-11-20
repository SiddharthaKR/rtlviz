"""Phase 5b: cone partitioning, Mermaid block diagrams and timing labels."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from types import SimpleNamespace

import pytest
import networkx as nx

from rtlviz import mermaid
from rtlviz.blocks import Block, Element, Partitioner, name_blocks, undriven_nets, undriven_positions
from rtlviz.diagram_sections import (ModuleView, block_flow, module_blocks, timing_label,
                                    undriven_details, undefined_operands, connectivity_diagnostics)
from rtlviz.graph import ModuleGraph
from rtlviz.frontend import elaborate
from rtlviz.generate import generate
from rtlviz.loader import load_design

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = Path(__file__).parent / 'fixtures/phase5b/pid_like.v'
PYRPL = Path(os.environ.get('RTLVIZ_PYRPL_RTL', ROOT / 'examples/pyrpl_src/pyrpl/fpga/rtl'))
PID_FILES = [PYRPL / f'red_pitaya_{b}_block.v' for b in ('pid', 'filter', 'lpf')]


def design_for(files, top, tmp_path, frontend='slang', **params):
    result = elaborate(files, top=top, cache_dir=tmp_path / 'cache', frontend=frontend,
                       params={k: str(v) for k, v in params.items()})
    return load_design(result, top=top).to_dict()


def mermaid_blocks(text):
    return [b for b in re.findall(r'```mermaid\n(.*?)\n```', text, re.S) if b.startswith('flowchart')]


def block_with(model, register):
    """The block holding a register whose (hierarchical) name ends in `register`."""
    for block in model.blocks:
        for e in block.elements:
            element = model.elements[e]
            if element.kind == 'register' and re.sub(r'\[[^\]]*\]', '', element.name).split('.')[-1] == register:
                return block
    return None


@pytest.mark.parametrize('literal', ['x', 'z'])
def test_undefined_constant_disclosure_without_frontend(literal):
    # P2 IR uses strings for constants and integers for wire identities. A
    # constant literal must be disclosed without entering the wiring graph.
    loc = {'file': 'shadow.v', 'line': 10, 'col': 1}
    module = dict(name='m', base_name='m', ports=[], registers=[], instances=[], memories=[],
                  nets={'kd_reg_s': dict(bits=[literal] * 10, src=loc, source_read=True),
                        'dpath.kd_reg_s': dict(bits=list(range(20, 30)), src={**loc, 'line': 20}),
                        'zero': dict(bits=['0'] * 10), 'one': dict(bits=['1'] * 10)},
                  cells={
                      'sum': dict(type='$add', parameters={}, src={**loc, 'line': 30},
                                  directions={'A': 'input', 'B': 'input', 'Y': 'output'},
                                  connections={'A': [literal] * 10, 'B': ['0'] * 10,
                                               'Y': list(range(40, 50))}),
                      'local': dict(type='$not', parameters={}, directions={'A': 'input', 'Y': 'output'},
                                    connections={'A': ['1'] * 10, 'Y': list(range(20, 30))})})
    graph = ModuleGraph(module).build()
    assert undriven_nets(module, graph) == ['kd_reg_s']
    assert undriven_positions(module, graph) == {'kd_reg_s': list(range(10))}
    assert not any('bits' in data for _, _, data in graph.graph.edges(data=True))
    model = SimpleNamespace(undriven=['kd_reg_s'], owner={'c:sum': 'sum_merge'})
    view = SimpleNamespace(module=module, model=model)
    details = '\n'.join(undriven_details(view, lambda src: f'[shadow.v:{src["line"]}](shadow.v#L{src["line"]})'))
    assert 'shadowed' in details and 'sum&#95;merge' not in details
    assert 'consumers not recoverable: the frontend replaced this undriven net with undefined constants' in details
    assert 'Possible consumers' not in details and 'Used by:' not in details
    assert all(f'#L{line}' in details for line in (10, 20))
    operand_rows = undefined_operands(view, lambda src: f'[shadow.v:{src["line"]}](shadow.v#L{src["line"]})')
    assert len(operand_rows) == 1
    assert 'sum&#95;merge operand A' in operand_rows[0] and '#L30' in operand_rows[0]
    # Same-valued literal declarations are not evidence of named reads.
    module['nets']['other_name'] = dict(bits=[literal] * 10)
    assert undriven_nets(module, graph) == ['kd_reg_s']
    # Without source-read evidence, only the operator fact is recoverable.
    del module['nets']['kd_reg_s']['source_read']
    assert undriven_nets(module, graph) == []
    module['cells']['sum']['connections']['A'] = ['0'] * 10
    assert undriven_nets(module, ModuleGraph(module).build()) == []


def test_partial_unknown_bits_report_positions_without_conflating_zero_one():
    module = dict(ports=[], registers=[], instances=[], memories=[],
                  nets={'mixed': dict(bits=['0', 'x', 'z', '1', 11, 12], offset=3, upto=0, source_read=True)},
                  cells={'use': dict(type='$not', parameters={}, directions={'A': 'input', 'Y': 'output'},
                                     connections={'A': ['0', 'x', 'z', '1', 11, 12], 'Y': [20]})})
    graph = ModuleGraph(module).build()
    assert undriven_positions(module, graph) == {'mixed': [1, 2, 4, 5]}
    assert undriven_nets(module, graph) == ['mixed']
    view = SimpleNamespace(module=module, model=SimpleNamespace(undriven=['mixed'], owner={}))
    details = '\n'.join(undriven_details(view, lambda src: 'source'))
    assert '&#91;8:7&#93;' in details and '&#91;5:4&#93;' in details
    module['nets']['mixed']['upto'] = 1
    details = '\n'.join(undriven_details(view, lambda src: 'source'))
    assert '&#91;7:6&#93;' in details and '&#91;4:3&#93;' in details


def test_operand_diagnostics_exclude_mux_defaults_and_remain_bounded():
    loc = {'file': 'logic.v', 'line': 5}
    cells = {f'sum{i}': dict(type='$add', src=loc, directions={'A': 'input', 'Y': 'output'},
                            connections={'A': ['x'] * 8, 'Y': [100 + i]}) for i in range(30)}
    cells['config'] = dict(type='$mux', src=loc, directions={'A': 'input'}, connections={'A': ['x']})
    cells['rdata'] = dict(type='$pmux', src=loc, directions={'A': 'input'}, connections={'A': ['x']})
    cells['reg'] = dict(type='$dff', src=loc, directions={'D': 'input'}, connections={'D': ['x']})
    module = dict(cells=cells, nets={}, ports=[])
    model = SimpleNamespace(undriven=[], owner={f'c:sum{i}': 'sum_merge' for i in range(30)})
    view = SimpleNamespace(module=module, model=model)
    link = lambda src: '[logic.v:5](logic.v#L5)'
    rows = undefined_operands(view, link)
    assert len(rows) == 30 and all('entirely undefined (x)' in row for row in rows)
    section = connectivity_diagnostics(view, link)
    assert section.count('entirely undefined') == 10 and '20 more' in section
    assert 'config' not in section and 'rdata' not in section
    assert len(section.encode()) < 4096
    # A real driverless operand is equally undefined; defined/partial operands are not.
    cells['sum0']['connections']['A'] = [10, 11]
    cells['sum1']['connections']['A'] = ['0', '1']
    cells['sum2']['connections']['A'] = ['x', '0']
    rows = undefined_operands(view, link)
    assert len(rows) == 28 and any('(undriven)' in row for row in rows)
    assert len(connectivity_diagnostics(view, lambda src: 'a' * 5000).encode()) < 4096


def test_source_reads_distinguish_shadowed_declarations_without_yosys():
    from rtlviz.parameters import top_parameters
    records, warnings = top_parameters([FIXTURE.with_name('generate_shadow.v')],
        top='generate_shadow', include_dirs=[], defines={}, params={'DERIVATIVE': '1'})
    record = records['generate_shadow']
    assert not warnings and record['read_provenance_reason'] is None
    reads = record['read_declarations']
    # The module-level declarations share source line 10, but only kd_reg_s
    # occurs on a RHS. Local kd_reg/r have distinct source declaration locations.
    assert any(r['name'] == 'kd_reg_s' and r['src']['line'] == 10 for r in reads)
    assert not any(r['name'] in {'kd_reg', 'kd_reg_r'} and r['src']['line'] == 10 for r in reads)


def test_loader_applies_read_provenance_only_to_exact_declaration(tmp_path):
    from rtlviz.ir import Module, Source
    from rtlviz.loader import apply_parameter_provenance
    source = str((tmp_path / 's.v').resolve())
    module = Module('m', 'm')
    module.nets = {'used': dict(bits=['x'], src=Source(source, 5, 2)),
                   'unused': dict(bits=['x'], src=Source(source, 6, 2)),
                   'local.used': dict(bits=['x'], src=Source(source, 7, 2))}
    netlist = tmp_path / 'net.json'
    netlist.with_suffix('.metadata.json').write_text(json.dumps(dict(revision='r',
        module_parameters={'m': dict(read_declarations=[dict(name='used',
            src=dict(file=source, line=5, col=2))])})))
    apply_parameter_provenance({'m': module}, netlist, 'r')
    assert module.nets['used']['source_read'] is True
    assert 'source_read' not in module.nets['unused']
    assert 'source_read' not in module.nets['local.used']


def assert_pid_structure(model, derivative, disconnected_derivative=False):
    error, p, i = block_with(model, 'error'), block_with(model, 'kp_reg'), block_with(model, 'int_reg')
    assert error.kind == 'trunk' and p.kind == 'branch' and i.kind == 'branch'
    assert len({error.name, p.name, i.name}) == 3
    # The integrator is a register recurrence collapsed inside the I branch.
    assert i.recurrences and any(model.elements[e].name.startswith('int_reg') for r in i.recurrences for e in r)
    assert not p.recurrences
    filters = [b for b in model.blocks if b.kind == 'instance' and b.name == 'pidfilter']
    merges = [b for b in model.blocks if b.kind == 'merge']
    assert len(filters) == 1 and len(merges) == 1
    merge = merges[0]
    assert {model.elements[e].type for e in merge.elements} <= {'$add', '$sub'}
    saturation = [b for b in model.blocks if b.saturation]
    assert len(saturation) == 1
    flow = block_flow(model)
    for edge in [(filters[0].name, error.name), (error.name, p.name), (error.name, i.name),
                 (p.name, merge.name), (i.name, merge.name), (merge.name, saturation[0].name)]:
        assert edge in flow, (edge, sorted(flow))
    d = block_with(model, 'kd_reg')
    if derivative:
        assert d is not None and d.kind == 'branch' and d.name not in {p.name, i.name}
        assert (error.name, d.name) in flow
        if disconnected_derivative:
            assert (d.name, merge.name) not in flow
            assert not nx.has_path(nx.DiGraph(flow), d.name, merge.name)
        else:
            assert (d.name, merge.name) in flow
        if disconnected_derivative:
            assert d.dead_end
    else:
        assert d is None
        assert not any('kd_reg' in model.elements[e].name for b in model.blocks for e in b.elements)
    return dict(trunk=error, p=p, i=i, merge=merge, saturation=saturation[0], filter=filters[0], d=d)


@pytest.mark.parametrize('frontend', ['slang', 'verilog'])
@pytest.mark.parametrize('named', [False, True])
@pytest.mark.parametrize('derivative', [0, 1])
def test_disconnected_generate_branch_survives_and_discloses_shadowing(tmp_path, frontend, named, derivative):
    fixture = FIXTURE.with_name('generate_shadow.v')
    rtl = tmp_path / 'shadow.v'
    text = fixture.read_text()
    if not named:
        text = text.replace('begin : dpath', 'begin')
    rtl.write_text(text)
    design = design_for([rtl], 'generate_shadow', tmp_path, frontend, DERIVATIVE=derivative)
    model, _ = module_blocks(design, 'generate_shadow')
    error = block_with(model, 'error')
    d = block_with(model, 'kd_reg')
    assert 'kd_reg_s' in model.undriven
    if derivative:
        assert d is not None and d.kind == 'branch' and d.dead_end
        assert block_with(model, 'kd_reg_r') is d and block_with(model, 'kd_reg_s') is d
        assert d is not block_with(model, 'kp_reg') and d is not block_with(model, 'int_reg')
        assert (error.name, d.name) in block_flow(model)
        assert not any(a == d.name for a, _ in block_flow(model))
        assert any(model.elements[e].type == '$sub' for e in d.elements)
    else:
        assert d is None
    from rtlviz.render import render_design
    pages = render_design(design, tmp_path / 'pages')
    body = Path(pages['generate_shadow']).read_text()
    assert 'Undriven input' in body and 'kd&#95;reg&#95;s' in body
    assert '](' in body and 'shadow.v:' in body
    if derivative:
        assert 'shadowed' in body and 'module-level' in body
        assert 'no path to a module output' in body
        disclosure = next(line for line in body.splitlines()
                          if line.startswith('- Undriven input') and 'kd&#95;reg&#95;s' in line)
        assert disclosure.count('shadow.v:') >= 2  # outer and local declarations
    diagnostics = body.split('### Connectivity diagnostics\n\n', 1)[1].split('\n\n', 1)[0]
    assert len(diagnostics.encode()) < 4096
    assert 'Possible consumers' not in diagnostics
    assert any('entirely undefined' in line and 'pid&#95;sum' in line for line in diagnostics.splitlines())
    assert all(mermaid.validate(diagram, 30) == [] for diagram in mermaid_blocks(body))


# ----- Mermaid safety ------------------------------------------------------

def test_label_escaping_and_validator_accepts_emitted_subset():
    diagram = mermaid.Diagram()
    diagram.node('b0', 'rect', ['quote " pipe | hash # semi ; <tag> & `tick`', '⟲ ≥1 × →'])
    diagram.node('b1', 'register', ['q[3:0]'])
    diagram.node('b2', 'memory', ['ram 16×8'], ('blackbox',))
    diagram.node('p0', 'port', ['end'])
    diagram.node('k0', 'control', ['control'])
    diagram.node('r0', 'recurrence', ['⟲'])
    diagram.subgraphs.append(('s0', 'block "x"', ['b1', 'b2']))
    diagram.edge('b0', 'b1', 'a|b [3:0] s')
    diagram.edge('b1', 'p0', None, dotted=True)
    diagram.edge('k0', 'r0', 'x', dotted=True)
    source = diagram.render()
    assert mermaid.validate(source, 7) == []
    for line in source.split('\n'):
        for body in re.findall(r'"(.*?)"', line):
            assert '|' not in body and '"' not in body and '`' not in body
            assert re.fullmatch(r'(?:[A-Za-z0-9 _.,:+=/()\[\]*?\'-]|#\d+;|<br/>)*', body)


@pytest.mark.parametrize('bad,problem', [
    ('flowchart LR\n    a0["x"]\n    a0 --> a1', 'undeclared node'),
    ('flowchart LR\n    end["x"]', 'reserved id'),
    ('flowchart LR\n    o1["x"]', 'edge marker'),
    ('flowchart LR\n    a0["x|y"]', 'unsupported syntax'),
    ('flowchart LR\n    a0["x"]\n    a0["y"]', 'duplicate id'),
    ('flowchart LR\n    subgraph s0 ["x"]\n        a0["x"]', 'unbalanced'),
    ('graph TD\n    a0["x"]', 'first line'),
    ('flowchart LR\n    a0["x"]\n    a1["y"]\n    a2["z"]', 'exceed limit'),
])
def test_validator_rejects_malformed(bad, problem):
    assert any(problem in p for p in mermaid.validate(bad, 2)), mermaid.validate(bad, 2)


def test_split_never_drops_edges():
    order = [f'n{i}' for i in range(7)]
    edges = [(order[i], order[i + 1], 'e', False) for i in range(6)]
    parts, cross = mermaid.split(order, edges, 3)
    assert [len(p) for p, _ in parts] == [3, 3, 1]
    assert len(cross) + sum(len(e) for _, e in parts) == len(edges)


def test_three_way_cones_use_intersection_for_shared_trunk():
    # ab is shared by A/B only; all three branches share root. ab must not
    # become part of the common trunk or be counted twice in branch membership.
    graph = nx.DiGraph([
        ('root', 'ab'), ('ab', 'a1'), ('a1', 'a2'), ('ab', 'b1'), ('b1', 'b2'),
        ('root', 'c1'), ('c1', 'c2'), ('a2', 'sum'), ('b2', 'sum'), ('c2', 'sum')])
    order = {n: i for i, n in enumerate(nx.lexicographical_topological_sort(graph))}
    groups = Partitioner(graph, order, {'sum': '$add'}).partition(set(graph))
    assert ('trunk', {'root'}) in groups
    assert sorted(n for _, members in groups for n in members) == sorted(graph)
    assert any('ab' in members and role == 'stage' for role, members in groups)


def test_override_names_are_unique_even_when_colliding_with_inferred_names():
    elements = {'c:a': Element('c:a', 'cell', '$add', 'sum'),
                'c:b': Element('c:b', 'cell', '$add', 'other')}
    blocks = [Block('', '', 'stage', 'inferred', ['c:a']),
              Block('sum_stage', 'custom', 'stage', 'confirmed', ['c:b'], override=True)]
    name_blocks(blocks, elements, {('c:a', 'c:b'): [{'net': 'sum'}]}, {})
    assert [b.name for b in blocks] == ['sum_stage', 'sum_stage_2']
    assert blocks[1].label == 'custom'


def test_timing_labels_follow_section_8_3():
    base = dict(gated=False, enables=[], unmodeled_routes=[], modeled_delays=[1])
    assert timing_label({**base, 'kind': 'exact'}) == '1 clk'
    assert timing_label({**base, 'kind': 'exact', 'gated': True}, diagram=True) == '1 clk | gated'
    assert timing_label({**base, 'kind': 'multi', 'modeled_delays': [1, 2]}) == '{1,2}'
    assert timing_label({**base, 'kind': 'conditional', 'modeled_delays': [2], 'enables': ['valid_i']}) == \
        '≥2 (en: valid_i)'
    assert timing_label({**base, 'kind': 'recurrent', 'first_influence': 1, 'modeled_delays': None}) == '⟲ ≥1'
    assert timing_label({**base, 'kind': 'fsm'}) == 'fsm'
    assert timing_label({**base, 'kind': 'unknown', 'label': 'CDC | clk_a 1'}) == 'CDC | clk_a 1'
    assert timing_label({**base, 'kind': 'unknown', 'label': 'unknown', 'reason': 'blackbox'}) == 'unknown: blackbox'
    assert timing_label({**base, 'kind': 'unavailable', 'unmodeled_routes': [{}]}).startswith(
        'unavailable: memory write→read not modeled; modeled: bypass 1 clk')


# ----- Cone partitioning on a PID-shaped fixture ---------------------------

@pytest.mark.parametrize('frontend', ['slang', 'verilog'])
@pytest.mark.parametrize('derivative', [0, 1])
def test_pid_like_partition(tmp_path, frontend, derivative):
    design = design_for([FIXTURE], 'pid_like', tmp_path, frontend, DERIVATIVE=derivative)
    model, analysis = module_blocks(design, 'pid_like')
    parts = assert_pid_structure(model, derivative)
    config = [b for b in model.blocks if b.kind == 'config']
    assert len(config) == 1
    assert {'set_kp', 'set_ki', 'set_sp'} <= {model.elements[e].name for e in config[0].elements}
    assert 'set_kp' in parts['p'].side_inputs and 'set_ki' in parts['i'].side_inputs
    assert analysis['pairs']['dat_i->dat_o']['kind'] == 'recurrent'

    # Check provenance against the elaborated IR, independently of partitioning.
    module = design['modules']['pid_like']
    for nets in model.edges.values():
        for net in nets:
            def bits_at(pin):
                cell, pin_name = pin
                if cell in {'input', 'output'}:
                    return next(p['bits'] for p in module['ports'] if p['name'] == pin_name)
                return module['cells'][cell]['connections'][pin_name]
            assert net['bits']
            assert set(net['bits']) <= set(bits_at(net['source'])) & set(bits_at(net['target']))
            assert net['width'] == len(net['bits'])

    # The top-level abstraction must project only the model's evidenced edges.
    view = ModuleView('pid_like', module, model, analysis, 30, {}, tmp_path)
    _, _, drawn = view.top()
    def top_id(e):
        if e in model.owner:
            return view.block_ids[model.owner[e]]
        return f'p{sorted(model.elements).index(e)}'
    projected = {(top_id(a), top_id(b)) for a, b in model.edges if top_id(a) != top_id(b)}
    assert {(a, b) for a, b, *_ in drawn} == projected


@pytest.mark.parametrize('limit', [1, 2, 8, 30])
def test_all_node_budgets_preserve_nodes_and_report_crossings(limit, tmp_path):
    view = ModuleView('m', {}, SimpleNamespace(blocks=[]), None, limit, {}, tmp_path)
    nodes = {f'e{i}': ('register', [f'q{i}'], ()) for i in range(5)}
    edges = [(f'e{i}', f'e{i + 1}', f'n{i} [0:0] u', False) for i in range(4)]
    texts, crossing = view.emit(nodes, list(nodes), edges, 'test', ('s0', set(nodes), 'block'))
    assert all(mermaid.validate(text, limit) == [] for _, text in texts)
    drawn_edges = sum(mermaid.EDGE.match(line) is not None for _, text in texts for line in text.splitlines())
    assert drawn_edges + len(crossing) == len(edges)
    for node in nodes:
        assert sum(line.strip().startswith(node + '[[') for _, text in texts
                   for line in text.splitlines()) == 1


def test_gen_page_sections_valid_deterministic_and_cache_stable(tmp_path):
    out = tmp_path / 'pages'
    options = dict(top='pid_like', out_dir=out, cache_dir=tmp_path / 'cache', frontend='slang',
                   params={'DERIVATIVE': '1'}, config_snapshot={'maxDiagramNodes': 30})
    response, error = generate([FIXTURE], **options)
    assert error is None
    page = Path(response['primary'])
    body = page.read_text()
    for name in ('diagram', 'blocks', 'paths', 'ports', 'regs'):
        assert f'<!-- GEN:BEGIN {name} -->' in body
    diagrams = mermaid_blocks(body)
    assert diagrams and all(mermaid.validate(d, 30) == [] for d in diagrams)
    top = diagrams[0]
    assert '#10226; recurrence: int_reg' in top  # ⟲ marks the integrator
    assert 'kd_* branch*' in top and 'kp_reg branch*' in top and 'saturation*' in top
    assert 'condition timing not analyzed' in body and 'reset is deasserted' in body
    assert '| dat&#95;i → dat&#95;o | recurrent | ⟲ ≥' in body
    # Manual notes survive; regenerating unchanged RTL is byte-identical, also
    # through the cached-inventory fast path (no re-elaboration) and with FSM.
    edited = page.read_bytes().replace(b'<!-- MANUAL:END -->', b'notes\n<!-- MANUAL:END -->')
    page.write_bytes(edited)
    response, error = generate([FIXTURE], **options)
    assert error is None and page.read_bytes() == edited
    (out / 'design_ir.json').unlink()
    response, error = generate([FIXTURE], **options)
    assert error is None and page.read_bytes() == edited
    response, error = generate([FIXTURE], include_fsm=True, **options)
    assert error is None
    assert page.read_text().count('<!-- GEN:BEGIN diagram -->') == 1
    assert mermaid_blocks(page.read_text())[0] == top


def test_max_diagram_nodes_split_and_cli(tmp_path):
    rtl = tmp_path / 'wide.v'
    lanes = '\n'.join(f'  always @(posedge clk) begin r{i} <= d{i} + 1; s{i} <= r{i} ^ d{i}; end'
                      for i in range(12))
    rtl.write_text('module wide(input clk, ' + ', '.join(f'input [3:0] d{i}' for i in range(12)) + ', ' +
                   ', '.join(f'output reg [3:0] s{i}' for i in range(12)) + ');\n' +
                   '  reg [3:0] ' + ', '.join(f'r{i}' for i in range(12)) + ';\n' + lanes + '\nendmodule\n')
    process = subprocess.run([sys.executable, '-m', 'rtlviz', 'gen', str(rtl), '--top', 'wide',
                              '--out', str(tmp_path / 'out'), '--cache-dir', str(tmp_path / 'cache'),
                              '--max-diagram-nodes', '8'], capture_output=True, text=True)
    assert process.returncode == 0, process.stderr
    response = json.loads(process.stdout)
    assert response['config_snapshot']['maxDiagramNodes'] == 8
    body = Path(response['primary']).read_text()
    diagrams = mermaid_blocks(body)
    assert len(diagrams) > 2
    assert all(mermaid.validate(d, 8) == [] for d in diagrams)
    assert all(mermaid.node_count(d) <= 8 for d in diagrams)
    assert '(part 1/' in body


def test_memory_blackbox_and_misalignment_are_visible(tmp_path):
    rtl = tmp_path / 'mix.v'
    rtl.write_text('''
(* blackbox *) module vendor_core(input clk, input [7:0] a, output [7:0] y); endmodule
module mix(input clk, input [7:0] x, input [7:0] z, input [3:0] wa, input [3:0] ra,
           input we, output reg [7:0] q, output [7:0] bb, output reg [8:0] m);
  reg [7:0] mem [0:15];
  reg [7:0] x1;
  always @(posedge clk) begin
    if (we) mem[wa] <= x;
    q <= mem[ra];
    x1 <= x;
    m <= x1 + z;
  end
  vendor_core core(.clk(clk), .a(x), .y(bb));
endmodule
''')
    out = tmp_path / 'out'
    response, error = generate([rtl], top='mix', out_dir=out, cache_dir=tmp_path / 'cache', frontend='verilog')
    assert error is None
    body = Path(response['primary']).read_text()
    diagrams = mermaid_blocks(body)
    assert all(mermaid.validate(d, 30) == [] for d in diagrams)
    top = diagrams[0]
    assert '16#215;8' in top and 'write#8594;read: not modeled' in top  # memory depth × width
    assert re.search(r'\[\("mem 16#215;8', top)
    assert 'class ' in top and 'blackbox' in top and 'cut: blackbox' in top
    assert 'classDef misaligned' in top and '#9888; misaligned' in top  # m: x 2 clk, z 1 clk
    assert '⚠ misaligned' in body
    assert 'unavailable' in re.search(r'\| x → q \|.*', body).group(0)
    assert 'blackbox cut at core' in re.search(r'\| x → bb \|.*', body).group(0)
    # No timing or connectivity edge is drawn through the blackbox or memory storage.
    model, _ = module_blocks(load_design(elaborate([rtl], top='mix', cache_dir=tmp_path / 'cache',
                                                  frontend='verilog'), top='mix').to_dict(), 'mix')
    for block in model.blocks:
        if block.kind in {'blackbox', 'memory'}:
            assert len(block.elements) == 1


def test_block_overrides_rename_move_and_warn(tmp_path):
    design = design_for([FIXTURE], 'pid_like', tmp_path, 'slang')
    overrides = {'kp_reg_branch': {'label': 'P path'},
                 'pid_like/integrator': {'label': 'I path', 'cells': ['ki_mult', 'int_reg', 'nope']}}
    model, _ = module_blocks(design, 'pid_like', overrides)
    p = block_with(model, 'kp_reg')
    assert p.label == 'P path' and p.confidence == 'confirmed'
    i = block_with(model, 'int_reg')
    assert i.name == 'integrator' and i.label == 'I path' and i.confidence == 'confirmed'
    assert block_with(model, 'ki_mult') is i and i.recurrences
    assert any('nope not found' in w for w in model.override_warnings)


def test_yaml_labels_are_presentation_only_and_reuse_inventory(tmp_path, monkeypatch):
    from rtlviz.config import load_config
    config_file = tmp_path / 'labels.yaml'
    config_file.write_text('blocks:\n  pid_like/kp_reg_branch:\n    label: P path\n')
    snapshot = load_config(config_file)
    options = dict(top='pid_like', out_dir=tmp_path / 'out', cache_dir=tmp_path / 'cache',
                   frontend='slang')
    before, error = generate([FIXTURE], **options)
    assert error is None
    def no_elaboration(*args, **kwargs):
        raise AssertionError('labels must reuse the elaborated inventory')
    monkeypatch.setattr('rtlviz.generate.elaborate', no_elaboration)
    after, error = generate([FIXTURE], config_snapshot=snapshot, **options)
    assert error is None and after['based_on_revision'] == before['based_on_revision']
    body = Path(after['primary']).read_text()
    assert 'P path' in mermaid_blocks(body)[0]
    assert '| P path | branch | confirmed |' in body


def test_missing_connectivity_and_timing_failure_are_explicit(tmp_path, monkeypatch):
    from rtlviz.analysis.register_depth import Analyzer
    from rtlviz.render import render_design
    design = design_for([FIXTURE], 'pid_like', tmp_path)
    def unavailable(*args, **kwargs):
        raise TimeoutError('test timing timeout')
    monkeypatch.setattr(Analyzer, 'analyze', unavailable)
    pages = render_design(design, tmp_path / 'failed-timing')
    body = Path(pages['pid_like']).read_text()
    assert 'Timing unavailable:' in body and 'test timing timeout' in body
    assert 'local connectivity only' in body
    assert mermaid_blocks(body)
    design['modules']['pid_like']['connectivity_available'] = False
    pages = render_design(design, tmp_path / 'old-ir')
    body = Path(pages['pid_like']).read_text()
    assert 'connectivity IR unavailable' in body
    assert not mermaid_blocks(body)


def test_verilog_frontend_numeric_parameter_is_not_a_string(tmp_path):
    rtl = tmp_path / 'p.v'
    rtl.write_text('module p #(parameter W = 2, parameter EN = 0)(input [W-1:0] a, output [W-1:0] y);\n'
                   'generate if (EN == 1) begin : g assign y = ~a; end else begin : h assign y = a; end\n'
                   'endgenerate\nendmodule\n')
    result = elaborate([rtl], top='p', cache_dir=tmp_path / 'cache', frontend='verilog',
                       params={'W': '5', 'EN': '1'})
    netlist = json.loads(result.netlist.read_text())['modules']['p']
    assert len(netlist['ports']['y']['bits']) == 5
    assert any(c['type'] == '$not' for c in netlist['cells'].values())


# ----- Real PyRPL PID (skips without the stock checkout) -------------------

def pyrpl_available():
    return all(f.is_file() for f in PID_FILES)


@pytest.mark.skipif(not pyrpl_available(), reason='stock PyRPL checkout is unavailable')
@pytest.mark.parametrize('frontend', ['slang', 'verilog'])
def test_real_pid_blocks(tmp_path, frontend):
    design = design_for(PID_FILES, 'red_pitaya_pid_block', tmp_path, frontend)
    model, analysis = module_blocks(design, 'red_pitaya_pid_block')
    assert_pid_structure(model, derivative=False)
    assert analysis['pairs']['dat_i->dat_o']['kind'] == 'recurrent'


@pytest.mark.skipif(not pyrpl_available(), reason='stock PyRPL checkout is unavailable')
@pytest.mark.parametrize('frontend', ['slang', 'verilog'])
def test_real_pid_derivative_one_acceptance(tmp_path, frontend):
    """Reviewer amendment: display the disconnected D cone and its shadowed,
    undriven module-level sum input; never invent a D-to-sum connection."""
    design = design_for(PID_FILES, 'red_pitaya_pid_block', tmp_path, frontend, DERIVATIVE=1)
    module = design['modules']['red_pitaya_pid_block']
    assert module['parameters']['DERIVATIVE'].strip() == '1'
    model, _ = module_blocks(design, 'red_pitaya_pid_block')
    parts = assert_pid_structure(model, derivative=True, disconnected_derivative=True)
    assert block_with(model, 'kd_reg_r') is parts['d']
    assert block_with(model, 'kd_reg_s') is parts['d']
    assert {'$mul', '$sub'} <= {model.elements[e].type for e in parts['d'].elements}
    assert 'kd_reg_s' in model.undriven
    from rtlviz.render import render_design
    pages = render_design(design, tmp_path / 'pages')
    body = Path(pages['red_pitaya_pid_block']).read_text()
    assert 'Undriven input' in body and 'kd&#95;reg&#95;s' in body
    assert 'module-level' in body and 'shadowed' in body
    source_label = 'red&#95;pitaya&#95;pid&#95;block.v:'
    assert source_label in body and '#L' in body
    disclosure = next(line for line in body.splitlines()
                      if line.startswith('- Undriven input') and 'kd&#95;reg&#95;s' in line)
    assert disclosure.count(source_label) >= 2
    assert 'config' not in disclosure and 'rdata' not in disclosure
    assert not any(line.startswith('- Undriven input `kd&#95;reg`') or
                   line.startswith('- Undriven input `kd&#95;reg&#95;r`') for line in body.splitlines())
    diagnostics = body.split('### Connectivity diagnostics\n\n', 1)[1].split('\n\n', 1)[0]
    assert 'Possible consumers' not in diagnostics and len(diagnostics.encode()) < 4096
    assert any('pid&#95;sum' in line and 'entirely undefined' in line and '#L325' in line
               for line in diagnostics.splitlines())
    assert diagnostics.count('consumers not recoverable:') <= 1
    assert all(mermaid.validate(diagram, 30) == [] for diagram in mermaid_blocks(body))


@pytest.mark.skipif(not pyrpl_available(), reason='stock PyRPL checkout is unavailable')
def test_real_pid_page_diagrams(tmp_path):
    response, error = generate(PID_FILES, top='red_pitaya_pid_block', out_dir=tmp_path / 'out',
                               cache_dir=tmp_path / 'cache', frontend='slang')
    assert error is None
    for page in response['pages'].values():
        for diagram in mermaid_blocks(Path(page).read_text()):
            assert mermaid.validate(diagram, 30) == []
    top = mermaid_blocks(Path(response['primary']).read_text())[0]
    assert 'pidfilter: red_pitaya_filter_block' in top and 'error trunk*' in top
    assert 'kp_reg branch*' in top and '#10226; recurrence: int_reg' in top
    assert 'pid_sum merge*' in top and 'saturation*' in top


def test_stock_pyrpl_node_budget_and_split_provenance(tmp_path):
    """Exercise every generated stock module, including separate PWM pages."""
    from rtlviz.config import load_config, resolve_files
    config_path = ROOT / 'examples/pyrpl.yaml'
    config = load_config(config_path)
    base = config_path.parent
    required = [base / name for name in config['files'] + config['stubs']]
    if not all(path.is_file() for path in required):
        pytest.skip('complete stock PyRPL checkout is unavailable')
    response, error = generate(resolve_files(config_path, config['files']), top=config['top'],
        out_dir=tmp_path / 'out', cache_dir=tmp_path / 'cache',
        frontend=config['frontend'], split_modules=config['split_modules'],
        include_dirs=[base / p for p in config['include_dirs']],
        stubs=[base / p for p in config['stubs']], xilinx=True, timeout=config['timeout'],
        config_snapshot={'maxDiagramNodes': 30})
    assert error is None
    diagrams = []
    for page in response['pages'].values():
        body = Path(page).read_text()
        diagrams.extend(mermaid_blocks(body))
        assert 'design elaborated in parts' in body
    assert diagrams
    assert all(mermaid.validate(diagram, 30) == [] for diagram in diagrams)
    assert any(record['child_key'] in response['pages'] for record in response['split_results'])
