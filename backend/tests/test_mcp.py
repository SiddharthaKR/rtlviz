"""P9: compact fact projection and actual MCP transports (WSL toolchain)."""
import asyncio
import json
import re
import os
from pathlib import Path
import subprocess
import sys

import pytest

from rtlviz.compact import compact, cap_text

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / 'backend/tests/fixtures/phase9/structural.json'


def test_compact_disclosures_and_cap():
    facts = dict(stale=True, based_on_revision='old', current_revision='new',
                 changed_files=['tiny.sv'], disclosures=['conditions incomplete'],
                 pairs={'u->y': dict(kind='unknown', reason='CDC', recurrent=True,
                     first_influence=None, history='unbounded', modeled_delays=[1],
                     unmodeled_routes=[dict(via='memory', element='ram', reason='write-to-read not modeled')],
                     assumptions=['assumed (clock_groups: g)'], kind_provisional=True)},
                 outputs={'y': dict(alignment='not_applicable')})
    text = compact(facts)
    for word in ('stale=true', 'old', 'new', 'tiny.sv', 'CDC', 'unbounded history',
                 'memory', 'modeled_delays', 'provisional', 'clock_groups', 'conditions incomplete'):
        assert word in text
    bounded = cap_text(text + '\n' + '\n'.join('NODE ' + 'x' * 100 for _ in range(200)))
    assert len(bounded) <= 8000
    assert 'TRUNCATED' in bounded and 'narrow' in bounded and '4 chars/token' in bounded
    assert 'TRUNCATED' in cap_text('x' * 9000)
    metadata = cap_text(compact(dict(stale=True, based_on_revision='old', current_revision='new',
        changed_files=['long-path-' + 'x' * 200 for _ in range(200)])))
    assert 'stale=true' in metadata and 'old' in metadata and 'new' in metadata
    assert 'CHANGED_FILES count=200' in metadata and 'TRUNCATED' in metadata


def test_structural_has_no_timing_dependency(monkeypatch):
    from rtlviz.structural import structural_query
    from rtlviz.analysis.register_depth import Analyzer
    monkeypatch.setattr(Analyzer, 'analyze', lambda *a, **k: pytest.fail('timing invoked'))
    design = json.loads(FIXTURE.read_text())
    got = structural_query(design, 'out', depth=12)
    text = compact(got)
    for word in ('out', 'opaque', 'source', 'child', 'input_data', 'structural', 'timing'):
        assert word in text
    assert any(e.get('src', {}).get('line') == 3 for e in got['edges'])
    assert 'fixture.sv:3' in text


def test_tools_in_process():
    from rtlviz.mcp_server import mcp
    async def check():
        names = {t.name for t in await mcp.list_tools()}
        assert names == {'rtl_ports', 'rtl_cone', 'rtl_path', 'rtl_regmap',
                         'rtl_summary', 'rtl_lint', 'rtl_fsm', 'rtl_warnings', 'rtl_facts_diff'}
        from rtlviz.mcp_server import ToolError
        with pytest.raises(ToolError, match='missing_p9.sv'):
            await mcp.call_tool('rtl_ports', {'files': ['missing_p9.sv'], 'top': 'tiny'})
    asyncio.run(check())


def test_stdio_client(tmp_path):
    # Raw newline-delimited JSON-RPC, exactly what MCP stdio clients send.
    requests = [
        dict(jsonrpc='2.0', id=1, method='initialize', params=dict(
            protocolVersion='2024-11-05', capabilities={}, clientInfo=dict(name='test', version='0'))),
        dict(jsonrpc='2.0', method='notifications/initialized'),
        dict(jsonrpc='2.0', id=2, method='tools/list'),
        dict(jsonrpc='2.0', id=3, method='tools/call', params=dict(
            name='rtl_ports', arguments={'files': ['missing_p9.sv'], 'top': 'tiny'})),
        dict(jsonrpc='2.0', id=4, method='tools/call', params=dict(
            name='rtl_path', arguments={'files': [str(ROOT / 'examples/tiny/two_stage.sv')],
                                        'top': 'two_stage', 'source': 'x', 'target': 'b'})),
        dict(jsonrpc='2.0', id=5, method='no/such'),
        dict(jsonrpc='2.0', id=6, method='ping'),
    ]
    run = subprocess.run([sys.executable, '-m', 'rtlviz.mcp_server'], cwd=str(ROOT), env=dict(os.environ),
                         input=''.join(json.dumps(r) + '\n' for r in requests),
                         capture_output=True, text=True, timeout=300)
    # stdout carries only protocol messages: one per request with an id.
    responses = {r['id']: r for r in map(json.loads, run.stdout.splitlines())}
    assert sorted(responses) == [1, 2, 3, 4, 5, 6], run.stderr
    init = responses[1]['result']
    assert init['protocolVersion'] == '2024-11-05' and 'tools' in init['capabilities']
    tools = responses[2]['result']['tools']
    assert len(tools) == 9 and all(t['inputSchema']['type'] == 'object' for t in tools)
    assert responses[3]['result']['isError'] and 'missing_p9.sv:0' in responses[3]['result']['content'][0]['text']
    path = responses[4]['result']
    assert not path['isError'], path and 'misaligned' in path['content'][0]['text']
    assert 'misaligned' in path['content'][0]['text']
    assert responses[5]['error']['code'] == -32601
    assert responses[6]['result'] == {}


@pytest.mark.parametrize('name,source,target,expected', [
    ('two_stage', 'x', 'b', ['delays', 'misaligned']),
    ('cdc_acc', 'u', 'y', ['CDC', 'unknown', 'unbounded']),
    ('accumulator', 'u', 'acc', ['recurrent', 'first influence', 'unbounded history']),
    ('ram_bypass', 'u', 'y', ['memory', 'unmodeled_routes', 'modeled_delays'])])
def test_tiny_path(tmp_path, monkeypatch, name, source, target, expected):
    from rtlviz.agent_api import execute
    import rtlviz.mcp_server as server
    monkeypatch.setattr(server, 'execute', lambda operation, **kw:
                        execute(operation, cache_dir=tmp_path / 'cache', **kw))
    paths = list((ROOT / 'examples').rglob(name + '.sv')) + list((ROOT / 'examples').rglob(name + '.v'))
    assert paths, name
    got = execute('path', files=[str(paths[0])], top=name, source=source,
                  target=target, cache_dir=tmp_path / 'cache')
    text = compact(got)
    assert not got.get('error'), text
    if name == 'two_stage':
        assert got['pairs']['x->b']['delays'] == [2]
    for word in expected:
        assert word in text
    async def check():
        result = await server.mcp.call_tool('rtl_path', dict(files=[str(paths[0])], top=name,
            source=source, target=target))
        output = '\n'.join(c.text for c in result)
        assert len(output) <= 8000
        for word in expected:
            assert word in output
    asyncio.run(check())


def test_transport_cap(monkeypatch):
    import rtlviz.mcp_server as server
    monkeypatch.setattr(server, 'execute', lambda *a, **kw: dict(nodes=[dict(name='x' * 200)] * 100))
    async def check():
        output = await server.mcp.call_tool('rtl_ports', {})
        text = '\n'.join(c.text for c in output)
        assert len(text) <= 8000
        assert 'TRUNCATED' in text and 'narrow' in text
    asyncio.run(check())


def test_shared_deadline_stops_blocking_discovery(tmp_path, monkeypatch):
    import time
    import rtlviz.agent_api as api
    def blocked(*args, **kwargs):
        time.sleep(5)
        raise AssertionError('worker should have been stopped')
    monkeypatch.setattr(api, 'prepare', blocked)
    started = time.monotonic()
    result = api.execute_bounded('ports', files=['tiny.sv'], top='tiny',
                                 require_fresh=True, timeout=0.05, cache_dir=tmp_path)
    assert time.monotonic() - started < 1
    assert result['error'] and 'timeout' in result['message']
    assert result['file'] == 'tiny.sv' and result['line'] == 0


def test_unknown_signal_error_has_revision(tmp_path):
    from rtlviz.agent_api import execute
    result = execute('cone', files=[str(ROOT / 'examples/tiny/two_stage.sv')],
        top='two_stage', signal='not_a_signal', cache_dir=tmp_path / 'cache')
    assert result['error'] and result['based_on_revision']
    assert result['current_revision'] == result['based_on_revision']


def test_withheld_pair_still_reports_modeled_route(tmp_path):
    from rtlviz.agent_api import execute
    candidates = list((ROOT / 'examples').rglob('ram_bypass.sv')) + list((ROOT / 'examples').rglob('ram_bypass.v'))
    result = execute('path', files=[str(candidates[0])], top='ram_bypass', source='u', target='y',
                     cache_dir=tmp_path / 'cache')
    pair = result['pairs']['u->y']
    assert pair['kind'] == 'unavailable' and pair['first_influence'] is None
    assert pair['modeled_first_influence'] == 1 and pair['modeled_delays'] == [1]
    text = compact(result)
    assert 'MODELED u->y modeled routes only: first influence 1 clk' in text
    assert 'overall timing withheld because of unmodeled memory route(s)' in text


def test_files_outside_config_design_get_actionable_error(tmp_path):
    from rtlviz.agent_api import execute
    config = tmp_path / 'other.yaml'
    config.write_text(json.dumps(dict(files=[str(ROOT / 'examples/tiny/cdc_acc.sv')], top='cdc_acc',
                                      split_modules={'not_here': {'frontend': 'slang'}})))
    result = execute('path', files=[str(ROOT / 'examples/tiny/two_stage.sv')], config=str(config),
                     top='two_stage', source='x', target='b', cache_dir=tmp_path / 'cache')
    assert result['error'] and 'two_stage.sv' in compact(result)
    assert 'omit config' in compact(result) and 'split' not in compact(result)
    # The same files alone still work.
    alone = execute('path', files=[str(ROOT / 'examples/tiny/two_stage.sv')], top='two_stage',
                    source='x', target='b', cache_dir=tmp_path / 'cache')
    assert not alone.get('error'), alone


def test_ports_are_independent_of_clock_groups(tmp_path):
    from rtlviz.agent_api import execute
    config = tmp_path / 'ports.yaml'
    config.write_text(json.dumps(dict(files=[str(ROOT / 'examples/tiny/two_stage.sv')],
        top='two_stage', clock_groups={'sys': ['clk:pos']})))
    result = execute('ports', config=str(config), cache_dir=tmp_path / 'cache')
    assert not result.get('error'), result
    assert 'clock_groups not applied' in compact(result)


def test_freshness_retains_projection(tmp_path):
    from rtlviz.agent_api import execute
    # Copy an accepted fixture unchanged: no new RTL or lint-loop edits.
    candidates = list((ROOT / 'examples').rglob('two_stage.sv')) + list((ROOT / 'examples').rglob('two_stage.v'))
    source = tmp_path / candidates[0].name
    source.write_bytes(candidates[0].read_bytes())
    args = dict(files=[str(source)], top='two_stage', cache_dir=tmp_path / 'cache')
    first = execute('ports', **args)
    assert not first.get('error'), first
    source.unlink()
    stale = execute('ports', **args)
    assert stale['stale'] and stale['based_on_revision'] == first['based_on_revision']
    required = execute('ports', require_fresh=True, timeout=0.1, **args)
    assert required['error'] and required['stale']
    assert 'stale-result' in required['message']


def test_real_pyrpl_dac(tmp_path, monkeypatch):
    if not (ROOT / 'examples/pyrpl_src').is_dir():
        pytest.skip('real PyRPL sources absent')
    from rtlviz.agent_api import execute
    result = execute('cone', config=str(ROOT / 'examples/pyrpl.yaml'),
                     signal='dac_dat_o', depth=16, timeout=120,
                     cache_dir=tmp_path / 'cache')
    text = compact(result)
    assert not result.get('error'), text
    for name in ('dac_dat_o', 'oddr_dac_dat', 'ODDR', 'dac_dat_a', 'dac_clk_1x',
                 'dac_a', 'i_dsp', 'dat_a_o', 'sum1', 'adc_clk'):
        assert name in text, name
    assert 'saturat' in text.lower()
    assert 'CDC' in text and 'timing' in text
    import rtlviz.mcp_server as server
    monkeypatch.setattr(server, 'execute', lambda operation, **kw:
                        execute(operation, cache_dir=tmp_path / 'cache', **kw))
    async def check():
        answers = []
        # A local agent can narrow following each exact boundary net. Every
        # individual response must fit the advertised context budget.
        for signal in ('dac_dat_o', 'dac_dat_a', 'dac_a', 'i_dsp.dat_a_o', 'i_dsp.sum1'):
            result = await server.mcp.call_tool('rtl_cone', dict(
                config=str(ROOT / 'examples/pyrpl.yaml'), signal=signal, depth=16, timeout=120))
            answer = '\n'.join(c.text for c in result)
            assert len(answer) <= 8000
            answers.append(answer)
        combined = '\n'.join(answers)
        for name in ('dac_dat_o', 'oddr_dac_dat', 'ODDR', 'dac_dat_a', 'dac_clk_1x',
                     'dac_a', 'i_dsp', 'dat_a_o', 'sum1', 'adc_clk'):
            assert name in combined, name
        assert 'saturat' in combined.lower() and 'CDC' in combined
    asyncio.run(check())


@pytest.mark.parametrize('operation,file,top,word', [
    ('ports', 'examples/tiny/two_stage.sv', 'two_stage', 'PORT'),
    ('summary', 'examples/tiny/two_stage.sv', 'two_stage', 'misaligned'),
    ('regmap', 'backend/tests/fixtures/phase8/register_bus.v', 'register_top', 'REGMAP'),
    ('lint', 'backend/tests/fixtures/phase12/tb_two_stage_clean.sv', 'tb_two_stage_clean', 'CLEAN'),
    ('fsm', 'examples/tiny/fsm_counter.sv', 'fsm_counter', 'FSM'),
    ('warnings', 'examples/tiny/cdc_acc.sv', 'cdc_acc', 'cdc')])
def test_other_operations(tmp_path, operation, file, top, word):
    from rtlviz.agent_api import execute
    result = execute(operation, files=[str(ROOT / file)], top=top, cache_dir=tmp_path / 'cache')
    assert not result.get('error'), result
    assert word in compact(result)


def test_summary_per_input_depths(tmp_path):
    from rtlviz.agent_api import execute
    result = execute('summary', files=[str(ROOT / 'examples/tiny/two_stage.sv')],
                     top='two_stage', cache_dir=tmp_path / 'cache')
    assert not result.get('error'), result
    assert {k: p['delays'] for k, p in result['pairs'].items() if k in {'x->b', 'y->b', 'z->b'}} == {
        'x->b': [2], 'y->b': [2], 'z->b': [1]}


def test_instance_path_uses_full_elaborated_parameters(tmp_path):
    from rtlviz.agent_api import execute
    result = execute('path', files=[str(ROOT / 'examples/tiny/two_filters.sv')],
        top='top', instance_path='top.f_b', source='u', target='y', cache_dir=tmp_path / 'cache')
    assert not result.get('error'), result
    assert result['pairs']['f_b.u->f_b.y']['delays'] == [1]
    assert 'parent context not applied' in compact(result)


def test_complete_is_independent_of_fresh(tmp_path):
    from rtlviz.agent_api import execute
    result = execute('path', files=[str(ROOT / 'examples/tiny/ram_bypass.sv')],
        top='ram_bypass', source='u', target='y', require_fresh=True,
        require_complete=True, cache_dir=tmp_path / 'cache')
    assert result['error'] and not result['stale']
    assert 'incomplete requested facts' in result['message']


@pytest.mark.parametrize('command,extra', [('gen', []), ('cone', ['--of', 'b']),
                                         ('load', ['--of', 'x'])])
def test_other_compact_cli_modes(tmp_path, command, extra):
    run = subprocess.run([sys.executable, '-m', 'rtlviz', command,
        str(ROOT / 'examples/tiny/two_stage.sv'), '--top', 'two_stage',
        '--format', 'compact', '--cache-dir', str(tmp_path / 'cache'),
        '--out', str(tmp_path / 'out'), *extra], capture_output=True, text=True)
    assert run.returncode == 0, run.stderr
    got = json.loads(run.stdout)
    assert got['compact'] and 'mermaid' not in got['compact']


def test_compact_cli_json(tmp_path):
    fixture = ROOT / 'examples/tiny/two_stage.sv'
    run = subprocess.run([sys.executable, '-m', 'rtlviz', 'path', str(fixture),
        '--top', 'two_stage', '--from', 'x', '--to', 'b', '--format', 'compact',
        '--out', str(tmp_path / 'out'), '--cache-dir', str(tmp_path / 'cache')],
        capture_output=True, text=True)
    assert run.returncode == 0, run.stderr
    got = json.loads(run.stdout)
    assert 'PATH' in got['compact'] and 'mermaid' not in got['compact']


def test_facts_diff_tool_reports_pipeline_change(tmp_path):
    from rtlviz.generate import generate
    from rtlviz.facts_store import FactsStore
    import rtlviz.mcp_server as server
    rtl = tmp_path / 'two_stage.sv'
    rtl.write_text((ROOT / 'examples/tiny/two_stage.sv').read_text())
    facts = tmp_path / 'facts'
    def gen():
        response, failure = generate([rtl], top='two_stage', frontend='verilog', out_dir=tmp_path / 'pages',
                                     cache_dir=tmp_path / 'cache', facts_dir=facts)
        assert failure is None, response
    gen()
    baseline = tmp_path / 'baseline.json'
    baseline.write_text(json.dumps(FactsStore(facts).latest('two_stage')) + '\n')
    s = rtl.read_text().replace('  logic [W:0] a;', '  logic [W:0] a;\n  logic [W-1:0] z_pipe;')
    s = s.replace("begin a <= '0; b <= '0; end", "begin a <= '0; b <= '0; z_pipe <= '0; end")
    rtl.write_text(s.replace('b <= a * z;', 'z_pipe <= z;\n      b <= a * z_pipe;'))
    gen()
    text = asyncio.run(server.mcp.call_tool('rtl_facts_diff', dict(
        module='two_stage', against=str(baseline), facts_dir=str(facts))))[0].text
    assert 'z_pipe' in text and 'z->b' in text and 'aligned' in text, text
    with pytest.raises(server.ToolError):
        asyncio.run(server.mcp.call_tool('rtl_facts_diff', {}))


def test_page_text_offsets_cover_everything_once():
    from rtlviz.compact import page_text
    text = '\n'.join(f'FACT {i} ' + 'x' * 90 for i in range(400))
    seen, offset = [], 0
    while True:
        page = page_text(text, offset)
        assert len(page) <= 8000
        body = [l for l in page.split('\n') if l.startswith('FACT')]
        seen += body
        m = re.search(r'offset=(\d+)', page)
        if not m:
            break
        offset = int(m.group(1))
    assert seen == text.split('\n')
    with pytest.raises(ValueError):
        page_text(text, 10_000)


def test_compact_drops_anonymous_cells_but_keeps_registers_and_names():
    text = compact(dict(nodes=[dict(name='$1.A', register=False), dict(name='$auto$ff.cc:1:slice$7.Q', register=True),
                               dict(name='kp_reg', register=True), dict(name='error', register=False)]))
    assert '$1.A' not in text and 'slice$7.Q' in text and 'kp_reg' in text and 'error' in text
    assert 'NODES omitted=1' in text


def test_warnings_signal_filter(tmp_path):
    from rtlviz.agent_api import execute
    report = execute('warnings', files=[str(ROOT / 'examples/tiny/cdc_acc.sv')], top='cdc_acc',
                     signal='y', cache_dir=tmp_path / 'cache')
    assert report['filter']['signal'] == 'y' and report['filter']['matched'] == len(report['warnings']) >= 1
    none = execute('warnings', files=[str(ROOT / 'examples/tiny/cdc_acc.sv')], top='cdc_acc',
                   signal='no_such_net', cache_dir=tmp_path / 'cache')
    assert none['warnings'] == [] and none['filter']['total'] >= 1


def test_fsm_cli_accepts_out(tmp_path):
    run = subprocess.run([sys.executable, '-m', 'rtlviz', 'fsm', str(ROOT / 'examples/tiny/fsm_counter.sv'),
                          '--top', 'fsm_counter', '--cache-dir', str(tmp_path / 'c'), '--out', str(tmp_path / 'o')],
                         capture_output=True, text=True, cwd=tmp_path)
    assert run.returncode == 0, run.stderr
    assert json.loads((tmp_path / 'o/fsm.json').read_text())['status'] == 'ok'
