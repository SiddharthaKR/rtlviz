"""P7 query acceptance: real P5a facts, CLI contract and cache performance."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from time import monotonic

import pytest

from rtlviz.analysis.register_depth import Analyzer
from rtlviz.frontend import elaborate, FrontendError
from rtlviz.loader import load_design
from rtlviz.queries import QueryEngine, query, query_filename
from rtlviz import mermaid

ROOT = Path(__file__).resolve().parents[2]
PID = ROOT / 'backend/tests/fixtures/phase5b/pid_like.v'


def assert_query_block_labels_match_module_page(artifact, design, config=None):
    from rtlviz.blocks import build_blocks
    from rtlviz.diagram_sections import ModuleView
    analyzer = Analyzer(design)
    base_names = {k: m.get('base_name') or k for k, m in analyzer.modules.items()}
    module_labels = {}
    blocks = [node for node in artifact['nodes'] if 'block' in node]
    assert blocks, 'query diagram must identify its P5b block provenance'
    for node in blocks:
        key = node['module']
        if key not in module_labels:
            shared = analyzer._shared(key)
            model = build_blocks(key, analyzer.modules[key], shared['graph'], shared['sccs'],
                                 (config or {}).get('blocks') or {}, base_names)
            module_view = ModuleView(key, analyzer.modules[key], model, None, 30, {}, ROOT)
            module_nodes, _, _ = module_view.top()
            module_labels[key] = {b.name: module_nodes[module_view.block_ids[b.name]][1][0]
                                  for b in model.blocks}
        assert node['label'][0] == module_labels[key][node['block']], node


@pytest.mark.parametrize('frontend', ['slang', 'verilog'])
@pytest.mark.parametrize('mode', ['path', 'cone', 'load'])
def test_pid_query_diagram_is_a_readable_block_slice(tmp_path, frontend, mode):
    got = query([PID], top='pid_like', mode=mode,
                source='dat_i' if mode == 'path' else None,
                target='dat_i' if mode == 'load' else 'dat_o',
                out_dir=tmp_path / 'out', cache_dir=tmp_path / 'cache', frontend=frontend)
    page = Path(got['primary'])
    body = page.read_text()
    diagrams = re.findall(r'```mermaid\n(.*?)\n```', body, re.S)
    assert len(diagrams) == 1
    diagram = diagrams[0]
    assert not mermaid.validate(diagram, 30)
    assert mermaid.node_count(diagram) < 20
    assert '$' not in diagram and '#36;' not in diagram
    assert not re.search(r'\.(?:A|B|Y)(?:[^\w]|$)', diagram)
    declarations = {mermaid.NODE.match(line)[1]: line for line in diagram.splitlines()
                    if mermaid.NODE.match(line)}
    def node(label):
        # Ports are matched exactly (a block label may mention a port name).
        if label in ('dat_i', 'dat_o'):
            return next(key for key, line in declarations.items() if f'(["{label}"])' in line)
        return next(key for key, line in declarations.items() if label in line)
    chain = {label: node(label) for label in
             ('dat_i', 'pidfilter', 'error trunk', 'kp_reg branch', 'int_', 'pid_sum merge', 'saturation', 'dat_o')}
    edges = {(match[1], match[3]) for line in diagram.splitlines()
             if (match := mermaid.EDGE.match(line))}
    for a, b in [('dat_i', 'pidfilter'), ('pidfilter', 'error trunk'),
                 ('error trunk', 'kp_reg branch'), ('error trunk', 'int_'),
                 ('kp_reg branch', 'pid_sum merge'), ('int_', 'pid_sum merge'),
                 ('pid_sum merge', 'saturation'), ('saturation', 'dat_o')]:
        assert (chain[a], chain[b]) in edges, (a, b, diagram)
    assert 'recurrence' in declarations[chain['int_']]
    if mode == 'path':
        assert len(page.read_bytes()) < 10_000
    assert '#L' in body and ' more' in body
    details = json.loads(page.with_suffix('.json').read_text())
    design = load_design(elaborate([PID], top='pid_like', cache_dir=tmp_path / 'cache',
                                   frontend=frontend), top='pid_like')
    assert_query_block_labels_match_module_page(details['diagram'], design)
    assert details['membership'] and details['source_nodes'] == got['nodes']
    assert all(e['evidence'] and all(p['bits'] for p in e['evidence'])
               for e in details['diagram']['edges'])


@pytest.mark.parametrize('frontend', ['slang', 'verilog'])
def test_opened_hierarchy_preserves_each_module_page_block_label(tmp_path, frontend):
    config = {'blocks': {'pid_like/pid_sum_merge': {'label': 'Summation'}}}
    got = query([PID], top='pid_like', mode='path', source='pidfilter.stage_a', target='dat_o',
                out_dir=tmp_path / 'out', cache_dir=tmp_path / 'cache', frontend=frontend,
                config_snapshot=config)
    artifact = json.loads(Path(got['primary']).with_suffix('.json').read_text())['diagram']
    design = load_design(elaborate([PID], top='pid_like', cache_dir=tmp_path / 'cache',
                                   frontend=frontend), top='pid_like')
    assert any(n.get('instance') == ['pidfilter'] for n in artifact['nodes'] if 'block' in n)
    assert any(n['label'][0] == 'Summation' for n in artifact['nodes'] if 'block' in n)
    assert_query_block_labels_match_module_page(artifact, design, config)


def test_query_slice_drops_off_slice_blocks_and_honors_labels(tmp_path):
    options = dict(top='pid_like', out_dir=tmp_path / 'out', cache_dir=tmp_path / 'cache', frontend='verilog')
    got = query([PID], mode='path', source='dat_i', target='kp_reg',
                config_snapshot={'blocks': {'pid_like/kp_reg_branch': {'label': 'P branch'}}}, **options)
    diagram = re.search(r'```mermaid\n(.*?)\n```', Path(got['primary']).read_text(), re.S)[1]
    assert 'P branch' in diagram and 'int_' not in diagram
    assert 'saturation' not in diagram and 'side inputs' not in diagram


def test_projected_pid_edges_have_only_slice_bit_evidence(tmp_path):
    from rtlviz.query_diagram import project_query
    design = load_design(elaborate([PID], top='pid_like', cache_dir=tmp_path / 'cache', frontend='verilog'), top='pid_like')
    engine = QueryEngine(Analyzer(design), ['dat_i', 'dat_o'])
    _, _, selected = engine.run('path', 'dat_i', 'dat_o')
    view = project_query(engine, selected, {})
    assert view.edges
    for evidence in view.evidence.values():
        for wire in evidence:
            a, b = tuple(wire['source']), tuple(wire['target'])
            assert a in selected and b in selected and engine.graph.has_edge(a, b)
            assert set(wire['bits']) <= set(engine.graph[a][b]['bits'])
            scope, source = engine.locations[a]
            target_scope, target = engine.locations[b]
            assert scope == target_scope
            module = engine.models[scope].module
            def bits(pin):
                cell, port = pin
                if cell in {'input', 'output'}:
                    return next(p['bits'] for p in module['ports'] if p['name'] == port)
                return module['cells'][cell]['connections'][port]
            assert set(wire['bits']) <= set(bits(source)) & set(bits(target))


def test_anonymous_query_nodes_use_operator_and_source_instead_of_pins(tmp_path):
    rtl = tmp_path / 'anonymous.v'
    rtl.write_text('module m(input [7:0] a,b, output [7:0] y); assign y = (a+b) * a; endmodule\n')
    got = query([rtl], top='m', mode='path', source='b', target='y', frontend='verilog',
                out_dir=tmp_path / 'out', cache_dir=tmp_path / 'cache')
    diagram = re.search(r'```mermaid\n(.*?)\n```', Path(got['primary']).read_text(), re.S)[1]
    assert '$' not in diagram and not re.search(r'\.(?:A|B|Y)(?:[^\w]|$)', diagram)
    # An isolated unnamed cell's fallback is explicit operator + source line.
    from rtlviz.blocks import Element
    from rtlviz.query_diagram import element_label
    assert element_label(Element('c:$101', 'cell', '$add', '$101y',
                                 src={'file': str(rtl), 'line': 1})) == 'add @anonymous.v:1'


def test_query_names_distinguish_endpoint_boundaries():
    assert query_filename('m', 'path', 'a-b', 'c') != query_filename('m', 'path', 'a', 'b-c')


def cli(*args):
    result = subprocess.run([sys.executable, '-m', 'rtlviz', *map(str, args)],
                            capture_output=True, text=True, cwd=ROOT)
    return result, json.loads(result.stdout)


@pytest.mark.parametrize('files,top,source,target', [
    ([ROOT / 'examples/tiny/two_stage.sv'], 'two_stage', 'x', 'b'),
    ([ROOT / 'examples/tiny/two_stage.sv'], 'two_stage', 'z', 'b'),
    ([ROOT / 'examples/tiny/mux_reg.sv'], 'mux_reg', 'u', 'q'),
    ([ROOT / 'examples/tiny/gated_two_stage.sv'], 'gated_two_stage', 'u', 'y'),
    ([ROOT / 'examples/tiny/mixed_edge.sv'], 'mixed_edge', 'u', 'y'),
    ([PID], 'pid_like', 'dat_i', 'dat_o'),
])
@pytest.mark.parametrize('frontend', ['verilog', 'slang'])
def test_query_agrees_with_analyze(files, top, source, target, frontend, tmp_path):
    options = dict(cache_dir=tmp_path / 'cache', frontend=frontend)
    result, expected = cli('analyze', *files, '--top', top, '--frontend', frontend,
                           '--cache-dir', options['cache_dir'])
    assert result.returncode == 0, result.stderr
    got = query(files, top=top, mode='path', source=source, target=target,
                out_dir=tmp_path / 'out', **options)
    assert got['pairs'][source + '->' + target] == expected['analysis']['pairs'][source + '->' + target]
    assert got['outputs'][target] == expected['analysis']['outputs'][target]
    from rtlviz.diagram_sections import paths_section
    from rtlviz.render import escape
    expected_row = next(line for line in paths_section(expected['analysis'], '').splitlines()
                        if line.startswith('| ' + escape(source + ' → ' + target) + ' |'))
    assert expected_row in Path(got['primary']).read_text()


@pytest.mark.parametrize('limit', [1, 2, 5])
def test_hierarchy_internal_endpoints_and_node_budget(tmp_path, limit):
    rtl = tmp_path / 'h.v'
    rtl.write_text('''module child(input clk, input a, output y);
reg mid; always @(posedge clk) mid <= a; assign y = mid; endmodule
module h(input clk, input a, output y);
wire n; child u(clk,a,n); child v(clk,n,y); endmodule
''')
    options = dict(top='h', out_dir=tmp_path / 'out', cache_dir=tmp_path / 'cache', frontend='verilog')
    got = query([rtl], mode='path', source='u.mid', target='y',
                config_snapshot={'maxDiagramNodes': limit}, **options)
    assert got['pairs']['u.mid->y']['delays'] == [1]
    assert got['pairs']['u.mid->y']['kind'] == 'exact'
    assert any(n['register'] for n in got['nodes'])
    body = Path(got['primary']).read_bytes()
    assert b'#L' in body
    diagrams = re.findall(r'```mermaid\n(.*?)\n```', body.decode(), re.S)
    assert diagrams and all(not mermaid.validate(d, limit) for d in diagrams)
    again = query([rtl], mode='path', source='u.mid', target='y',
                  config_snapshot={'maxDiagramNodes': limit}, **options)
    assert Path(again['primary']).read_bytes() == body
    cone = query([rtl], mode='cone', target='v.a', **options)
    loads = query([rtl], mode='load', target='u.mid', **options)
    assert cone['pairs'] and loads['pairs']


def test_cached_query_under_one_second_without_elaboration_or_analysis(tmp_path, monkeypatch):
    rtl = ROOT / 'examples/tiny/two_stage.sv'
    options = dict(top='two_stage', out_dir=tmp_path / 'out', cache_dir=tmp_path / 'cache', frontend='verilog')
    query([rtl], mode='path', source='x', target='b', **options)
    def forbidden(*args, **kwargs):
        raise AssertionError('valid query cache must reuse elaboration and shared analysis')
    monkeypatch.setattr('rtlviz.generate.elaborate', forbidden)
    # Lookup is allowed, but every module must already have its shared timing.
    original_shared = Analyzer._shared
    def cached_only(self, key):
        assert self.shared_analysis_key(key) in self.cache, 'shared analysis was not restored'
        return original_shared(self, key)
    monkeypatch.setattr(Analyzer, '_shared', cached_only)
    start = monotonic()
    got = query([rtl], mode='path', source='z', target='b',
                config_snapshot={'maxDiagramNodes': 3}, **options)
    assert monotonic() - start < 1.0
    assert got['pairs']['z->b']['delays'] == [1]


def test_cuts_and_unknown_no_path(tmp_path):
    rtl = tmp_path / 'cut.v'
    rtl.write_text('''(* blackbox *) module bb(input a, output y); endmodule
module m(input a, input unused, output y); bb u(a,y); endmodule
''')
    options = dict(top='m', out_dir=tmp_path / 'out', cache_dir=tmp_path / 'cache', frontend='verilog')
    got = query([rtl], mode='path', source='a', target='y', **options)
    assert got['pairs']['a->y']['delays'] is None
    assert any('blackbox' in d for d in got['disclosures'])
    assert 'blackbox' in Path(got['primary']).read_text()
    boundary = query([rtl], mode='path', source='a', target='u.y', **options)
    assert boundary['pairs']['a->u.y']['delays'] is None
    assert boundary['pairs']['a->u.y']['kind'] == 'unknown'
    entry = query([rtl], mode='path', source='a', target='u.a', **options)
    assert entry['pairs']['a->u.a']['delays'] == [0]
    for source, message in [('absent', 'unknown signal'), ('unused', 'no path')]:
        with pytest.raises(ValueError, match=message):
            query([rtl], mode='path', source=source, target='y', **options)


def test_cli_config_selection_and_v2_failure(tmp_path):
    cfg = tmp_path / 'rtlviz.yaml'
    cfg.write_text(f'files: [{json.dumps(str(PID))}]\ntop: pid_like\nfrontend: verilog\noutput_dir: pages\n')
    result, got = cli('path', '--config', cfg, '--from', 'dat_i', '--to', 'dat_o',
                      '--cache-dir', tmp_path / 'cache')
    assert result.returncode == 0, result.stderr
    assert Path(got['primary']).parent == tmp_path / 'pages/queries'
    for args in [('--deep',), ('--no-budget',), ('--from', 'absent', '--to', 'dat_o')]:
        result, error = cli('path', '--config', cfg, '--cache-dir', tmp_path / 'cache', *args)
        assert result.returncode != 0 and error['status'] == 'error'
        assert error['file'] and isinstance(error['line'], int)
        assert ('unavailable in v1' if args[0] != '--from' else 'unknown signal') in error['message']


def test_source_edit_invalidates_query_and_failure_retains_marked_facts(tmp_path):
    rtl = tmp_path / 'm.v'
    rtl.write_text('module m(input clk, input a, output reg y); always @(posedge clk) y <= a; endmodule\n')
    options = dict(top='m', out_dir=tmp_path / 'out', cache_dir=tmp_path / 'cache', frontend='verilog')
    first = query([rtl], mode='path', source='a', target='y', **options)
    rtl.write_text('module m(input clk, input a, output reg y); reg mid; always @(posedge clk) begin mid <= a; y <= mid; end endmodule\n')
    second = query([rtl], mode='path', source='a', target='y', **options)
    assert second['based_on_revision'] != first['based_on_revision']
    assert second['pairs']['a->y']['delays'] == [2]
    rtl.write_text('module m( syntax broken\n')
    with pytest.raises(FrontendError) as failure:
        query([rtl], mode='path', source='a', target='y', **options)
    retained = failure.value.query_result
    assert retained['stale'] and retained['based_on_revision'] == second['based_on_revision']
    assert str(rtl.resolve()) in retained['changed_files']
    body = Path(retained['primary']).read_text()
    assert 'Stale: query failed' in body and 'line refs from' in body and 'file changed' in body


def test_summary_cache_roundtrip_preserves_cuts_and_routes(tmp_path):
    from rtlviz.query_cache import encode, decode
    rtl = tmp_path / 'h.v'
    rtl.write_text('''module c(input clk, input a, output reg y); always @(posedge clk) y <= a; endmodule
module h(input clk, input a, output y); c u(clk,a,y); endmodule
''')
    design = load_design(elaborate([rtl], top='h', cache_dir=tmp_path / 'cache', frontend='verilog'), top='h')
    first = Analyzer(design)
    expected = first.analyze()
    second = Analyzer(design)
    second.cache = decode(json.loads(json.dumps(encode(first.cache))))
    assert second.analyze() == expected
    assert not second.analysis_runs


def test_endpoint_expansion_binds_distinct_clock_domains_and_edges(tmp_path):
    rtl = tmp_path / 'h.v'
    rtl.write_text('''module c(input clk, input a, output reg y);
reg mid; always @(posedge clk) begin mid <= a; y <= mid; end endmodule
module h(input c1, input c2, input a, output y); wire n; c u(c1,a,n); c v(c2,n,y); endmodule
''')
    design = load_design(elaborate([rtl], top='h', cache_dir=tmp_path / 'cache', frontend='verilog'), top='h')
    engine = QueryEngine(Analyzer(design), ['u.mid', 'v.y'])
    pairs, _, members = engine.run('path', 'u.mid', 'v.y')
    pair = pairs['u.mid->v.y']
    assert pair['kind'] == 'unknown' and pair['delays'] is None and pair['reason'] == 'CDC'
    assert {d['source'] for d in pair['domains']} == {'c1', 'c2'}
    # Every selected relation is an accepted local arc, an observed endpoint
    # bit tap, or an exact child port boundary; no cut is traversable.
    for a, b, data in engine.graph.edges(data=True):
        if a not in members or b not in members:
            continue
        if a not in engine.locations:
            assert a == ('query_from', 'u.mid')
            prefix, pin = engine.locations[b]
            model = engine.models[prefix]
            bits = engine.endpoint_specs['u.mid'][3]['bits']
            assert any(pin in model.sinks.get(bit, []) for bit in bits)
        else:
            pa, la = engine.locations[a]
            pb, lb = engine.locations[b]
            if pa == pb:
                assert engine.models[pa].graph.has_edge(la, lb)
            elif len(pa) < len(pb):
                assert pb[:-1] == pa and la == (pb[-1], lb[1]) and lb[0] == 'input'
            else:
                assert pa[:-1] == pb and lb == (pa[-1], la[1]) and la[0] == 'output'
    assert not any(engine.graph.has_edge(a, b) for a, b, _ in engine.cuts)


def test_cached_cli_under_one_second(tmp_path):
    rtl = tmp_path / 'm.v'
    rtl.write_text('module m(input clk, input a, output reg y); always @(posedge clk) y <= a; endmodule\n')
    cfg = tmp_path / 'rtlviz.yaml'
    cfg.write_text('files: [m.v]\ntop: m\nfrontend: verilog\noutput_dir: pages\n')
    args = ('path', '--config', cfg, '--from', 'a', '--to', 'y', '--cache-dir', tmp_path / 'cache')
    cold, _ = cli(*args)
    assert cold.returncode == 0, cold.stderr
    start = monotonic()
    warm, got = cli(*args)
    elapsed = monotonic() - start
    assert warm.returncode == 0, warm.stderr
    assert elapsed < 1.0, f'cached CLI took {elapsed:.3f}s'
    assert got['pairs']['a->y']['delays'] == [1]


def test_cone_and_load_include_local_logic_without_top_port_path(tmp_path):
    rtl = tmp_path / 'm.v'
    rtl.write_text('''module m(input clk, output reg y);
(* keep *) reg a; (* keep *) wire local_load = ~a;
always @(posedge clk) begin a <= ~a; y <= 0; end endmodule
''')
    options = dict(top='m', out_dir=tmp_path / 'out', cache_dir=tmp_path / 'cache', frontend='verilog')
    for mode in ('cone', 'load'):
        got = query([rtl], mode=mode, target='a', **options)
        assert got['nodes'] and not got['pairs']
        assert any('local structural' in d for d in got['disclosures'])


@pytest.mark.parametrize('fixture,top,source,target,via', [
    ('ram_bypass.sv', 'ram_bypass', 'u', 'y', 'memory'),
    ('split_top.v', 'split_top', 'd', 'q', 'split'),
])
def test_unmodeled_cuts_never_gain_a_finite_delay(fixture, top, source, target, via, tmp_path):
    files = [ROOT / 'examples/tiny' / fixture]
    options = {}
    if via == 'split':
        files.append(ROOT / 'examples/tiny/split_child.sv')
        options['split_modules'] = {'split_child': {'frontend': 'slang'}}
    got = query(files, top=top, mode='path', source=source, target=target,
                out_dir=tmp_path / 'out', cache_dir=tmp_path / 'cache', frontend='verilog', **options)
    pair = got['pairs'][source + '->' + target]
    assert pair['delays'] is None
    assert any(r['via'] == via for r in pair['unmodeled_routes'])


def test_real_pid_skips_without_upstream(tmp_path):
    directory = Path(os.environ.get('RTLVIZ_PYRPL_RTL', ROOT / 'examples/pyrpl_src/pyrpl/fpga/rtl'))
    if not (directory / 'red_pitaya_pid_block.v').is_file():
        pytest.skip('real PyRPL sources absent')
    files = [directory / f'red_pitaya_{block}_block.v' for block in ('pid', 'filter', 'lpf')]
    if not all(p.is_file() for p in files):
        pytest.skip('real PyRPL PID dependencies absent')
    result = elaborate(files, top='red_pitaya_pid_block', cache_dir=tmp_path / 'cache', frontend='verilog')
    expected = Analyzer(load_design(result, top='red_pitaya_pid_block')).analyze()
    got = query(files, top='red_pitaya_pid_block', mode='path', source='dat_i', target='dat_o',
                out_dir=tmp_path / 'out', cache_dir=tmp_path / 'cache', frontend='verilog')
    assert got['pairs']['dat_i->dat_o'] == expected['pairs']['dat_i->dat_o']
