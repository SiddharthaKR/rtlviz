#!/usr/bin/env bash
# Phase 11 acceptance run (WSL Ubuntu-22.04). Usage: bash run.sh <worktree>
# Generates inst/tb skeletons for the PID block and fsm_counter outside the RTL
# tree, then lints/compiles them without hand edits and compares to the IR.
set -u
W=${1:-/mnt/c/Users/siddh/Documents/Personal/RTLVIZ-p11}
OUT=$W/docs/verification/phase11
source ~/tools/oss-cad-suite/environment >/dev/null 2>&1
export PYTHONPATH=$W/backend
PY=~/rtlviz/.venv/bin/python
S=/home/siddhartha/rtlviz/examples/pyrpl_src/pyrpl/fpga/rtl
PID="$S/red_pitaya_pid_block.v $S/red_pitaya_filter_block.v $S/red_pitaya_lpf_block.v"
FSM=$W/examples/tiny/fsm_counter.sv
WORK=~/p11verify; rm -rf $WORK; mkdir -p $WORK; cd $WORK

run() { echo "\$ $*"; "$@"; echo "[exit $?]"; }
gen() { out=$1; shift; echo "\$ $* > $out"; "$@" > "$out"; echo "[exit $?]"; }

{
echo "# tools"; verilator --version; iverilog -V 2>&1 | head -1
echo; echo "# generation (stdout is one JSON object per command)"
gen inst_fsm.json $PY -m rtlviz inst $FSM --module fsm_counter
gen inst_pid.json $PY -m rtlviz inst $PID --module red_pitaya_pid_block
gen tb_fsm.json $PY -m rtlviz tb $FSM --module fsm_counter --style sv --out tb
gen tb_pid.json $PY -m rtlviz tb $PID --module red_pitaya_pid_block --style sv --out tb
gen cocotb_fsm.json $PY -m rtlviz tb $FSM --module fsm_counter --style cocotb --out cocotb_fsm
gen cocotb_pid.json $PY -m rtlviz tb $PID --module red_pitaya_pid_block --style cocotb --out cocotb_pid
for f in *.json; do $PY -c 'import json,sys; d=json.load(open(sys.argv[1])); print(sys.argv[1], d["status"], "stale=%s" % d["stale"], d.get("latency", ""))' $f; done
} > $OUT/generate.txt 2>&1

{
echo "# Verilator --lint-only (default warning set; --timing for TB delays; --timescale gives untimed DUT modules a default)"
run verilator --lint-only --timing --timescale 1ns/1ps --top-module tb_fsm_counter -Itb $FSM tb/tb_fsm_counter.sv
run verilator --lint-only --timing --timescale 1ns/1ps --top-module tb_red_pitaya_pid_block -Itb $PID tb/tb_red_pitaya_pid_block.sv 2>&1 | grep '^%' | sed 's/:[0-9]*:[0-9]*:.*//' | sort | uniq -c
echo "# PID DUT alone, no TB: the same warnings are pre-existing in upstream RTL (fatal by default)"
run verilator --lint-only --top-module red_pitaya_pid_block $PID 2>&1 | grep '^%' | sed 's/:[0-9]*:[0-9]*:.*//' | sort | uniq -c
echo "# PID with -Wno-fatal: errors and TB-located warnings"
verilator --lint-only -Wno-fatal --timing --timescale 1ns/1ps --top-module tb_red_pitaya_pid_block -Itb $PID tb/tb_red_pitaya_pid_block.sv > vl_pid.log 2>&1; echo "[exit $?]"
echo "errors: $(grep -c '^%Error' vl_pid.log)"; echo "warnings located in generated TB files: $(grep '^%Warning' vl_pid.log | grep -c 'tb/tb_')"
echo "warnings located in DUT sources: $(grep '^%Warning' vl_pid.log | grep -c "$S")"
echo "# -Wall: warnings located in generated TB files"
for t in fsm_counter red_pitaya_pid_block; do
  src=$([ $t = fsm_counter ] && echo $FSM || echo $PID)
  verilator --lint-only -Wall -Wno-fatal --timing --timescale 1ns/1ps --top-module tb_$t -Itb $src tb/tb_$t.sv 2>&1 | grep '^%Warning' | grep "tb/tb_$t" ; echo "tb_$t -Wall TB-located warnings: $(verilator --lint-only -Wall -Wno-fatal --timing --timescale 1ns/1ps --top-module tb_$t -Itb $src tb/tb_$t.sv 2>&1 | grep '^%Warning' | grep -c "tb/tb_$t")"
done
} > $OUT/verilator.txt 2>&1

{
echo "# iverilog -g2012"
run iverilog -g2012 -Itb -s tb_fsm_counter -o fsm.vvp $FSM tb/tb_fsm_counter.sv
run vvp -n fsm.vvp
echo "# PID DUT alone with plain -g2012 fails in upstream RTL (int_shr used before declaration):"
run iverilog -g2012 -s red_pitaya_pid_block -o dut.vvp $PID 2>&1 | grep -v 'Padding\|Port 3'
echo "# -gno-strict-declaration is Icarus's documented relaxation (rtlviz's pyslang frontend uses AllowUseBeforeDeclare)"
run iverilog -g2012 -gno-strict-declaration -Itb -s tb_red_pitaya_pid_block -o pid.vvp $PID tb/tb_red_pitaya_pid_block.sv 2>&1 | grep -v 'Padding\|Port 3'
run vvp -n pid.vvp
} > $OUT/iverilog.txt 2>&1

{
echo "# cocotb is not installed: validate generated Python with py_compile + ast only"
for t in cocotb_fsm/test_fsm_counter.py cocotb_pid/test_red_pitaya_pid_block.py; do run $PY -m py_compile $t; done
$PY - <<'P'
import ast
for path in ('cocotb_fsm/test_fsm_counter.py', 'cocotb_pid/test_red_pitaya_pid_block.py'):
    tree = ast.parse(open(path).read())
    names = [n.targets[0].id for n in tree.body if isinstance(n, ast.Assign)]
    funcs = [n.name for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
    print(path, 'constants:', names, 'functions:', funcs, 'LATENCY' in ' '.join(names))
P
echo "# Makefiles (not executed: requires cocotb-config)"; cat cocotb_pid/Makefile
} > $OUT/cocotb.txt 2>&1

$PY - "$PID" "$FSM" > $OUT/ir_match.txt 2>&1 <<'P'
"""Every generated width, signedness and parameter name/value matches the IR."""
import json, re, sys
from pathlib import Path
from rtlviz.frontend import elaborate
from rtlviz.loader import load_design
cases = [('red_pitaya_pid_block', sys.argv[1].split(), 'inst_pid.json'), ('fsm_counter', [sys.argv[2]], 'inst_fsm.json')]
for top, files, inst_json in cases:
    module = load_design(elaborate([Path(f) for f in files], top=top, cache_dir=Path('irc')), top=top).to_dict()['modules'][top]
    inst = json.load(open(inst_json))
    tb = Path(f'tb/tb_{top}.sv').read_text()
    problems = []
    decl = re.compile(r'^\s*(?:logic|wire)\s+(signed\s+)?(?:\[(\d+):(\d+)\]\s+)?(\w+);', re.M)
    for text, label in ((inst['text'], 'inst'), (tb, 'tb')):
        found = {m[4]: (bool(m[1]), (abs(int(m[2]) - int(m[3])) + 1) if m[2] else 1) for m in decl.finditer(text)}
        for p in module['ports']:
            if found.get(p['name']) != (p['signed'], p['width']):
                problems.append(f'{label}: {p["name"]} {found.get(p["name"])} != IR {(p["signed"], p["width"])}')
        for name, value in module['parameters'].items():
            if not re.search(rf'\.{name}\s+\({re.escape(value)}\)', text):
                problems.append(f'{label}: parameter {name}={value} missing')
        if len(found) != len(module['ports']):
            problems.append(f'{label}: {len(found)} declarations for {len(module["ports"])} ports')
    # Names also appear as declared names in the top's RTL source text.
    source = Path(files[0]).read_text()
    for name in module['parameters']:
        if not re.search(rf'\bparameter\b[^;)]*?\b{name}\s*=', source):
            problems.append(f'parameter {name} not declared in {files[0]}')
    for p in module['ports']:
        if not re.search(rf'\b{p["name"]}\b', source):
            problems.append(f'port {p["name"]} not found in {files[0]}')
    print(top, 'ports:', len(module['ports']), 'parameters:', dict(module['parameters']))
    print(top, 'mismatches:', problems or 'none')
P
# Stored with a .txt suffix so the repo's workspace index never sees them as RTL.
rm -rf $OUT/generated; mkdir -p $OUT/generated
for f in tb/*.sv tb/*.svh cocotb_fsm/test_fsm_counter.py cocotb_pid/test_red_pitaya_pid_block.py; do
  cp $f $OUT/generated/$(basename $f).txt
done
cp cocotb_pid/Makefile $OUT/generated/Makefile.red_pitaya_pid_block.txt
$PY -c 'import json; print(json.load(open("inst_pid.json"))["text"], end="")' > $OUT/generated/inst_red_pitaya_pid_block.svh.txt
$PY -c 'import json; print(json.load(open("inst_fsm.json"))["text"], end="")' > $OUT/generated/inst_fsm_counter.svh.txt
echo done
