"""Run the real public PID and full PyRPL frontend acceptance checks."""
import json
from collections import Counter
from pathlib import Path
import sys
import re

from rtlviz.frontend import FrontendError, elaborate
from rtlviz.config import load_config, resolve_files

root = Path(__file__).resolve().parents[1]
rtl = root / 'examples/pyrpl_src/pyrpl/fpga/rtl'
cases = {
    'pid': ('red_pitaya_pid_block', [rtl / name for name in
             ['red_pitaya_pid_block.v', 'red_pitaya_filter_block.v', 'red_pitaya_lpf_block.v']]),
    'pyrpl': ('red_pitaya_top', [rtl / name for name in re.findall(
        r'^read_verilog\s+\$path_rtl/(\S+)', (rtl.parent / 'red_pitaya_vivado.tcl').read_text(), re.M)
        if name != 'red_pitaya_ps.v']),
}
case = sys.argv[1]
top, files = cases[case]
try:
    # Public repository lacks generated Vivado system_wrapper. Use the original
    # PS module declaration as a -lib blackbox; no invented port widths.
    stubs = [rtl / 'red_pitaya_ps.v'] if case == 'pyrpl' else []
    frontend = 'verilog' if case == 'pyrpl' else 'slang'
    split_modules = {}
    if case == 'pyrpl':
        config_path = root / 'examples/pyrpl.yaml'
        config = load_config(config_path)
        files = resolve_files(config_path, config['files'])
        frontend = config['frontend']
        split_modules = config.get('split_modules', {})
    result = elaborate(files, top=top, xilinx=(case == 'pyrpl'), stubs=stubs,
                       include_dirs=[rtl], timeout=120, frontend=frontend, split_modules=split_modules)
    design = json.loads(result.netlist.read_text())
    counts = Counter(c['type'] for m in design['modules'].values() for c in m.get('cells', {}).values())
    again = elaborate(files, top=top, xilinx=(case == 'pyrpl'), stubs=stubs,
                      include_dirs=[rtl], timeout=120, frontend=frontend, split_modules=split_modules)
    report = dict(case=case, modules=len(design['modules']), cell_types=dict(counts),
                  cache_hit=again.cache_hit, revision=result.revision, netlist=str(result.netlist),
                  frontend=result.frontend, warnings=result.warnings, split_results=result.split_results)
    print(json.dumps(report, indent=2))
    assert again.cache_hit
    assert counts['$mul'] > 0
    assert any(counts[k] > 0 for k in ['$dff', '$sdff', '$dffe', '$sdffe'])
except FrontendError as exc:
    print(str(exc), file=sys.stderr)
    raise SystemExit(1)
