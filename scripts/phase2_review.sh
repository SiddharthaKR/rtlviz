#!/usr/bin/env bash
# Run inside WSL from this checkout. No writes outside the checkout.
set -euo pipefail
cd "$(dirname "$0")/.."
source "$HOME/tools/oss-cad-suite/environment" >/dev/null 2>&1
export PYTHONPATH=backend
export PYTHONDONTWRITEBYTECODE=1
python_bin="$HOME/rtlviz/.venv/bin/python"
output=docs/verification/phase2
mkdir -p "$output"
"$python_bin" -m pytest backend/tests -q -p no:cacheprovider \
    --basetemp=.rtlviz/phase2-tests >"$output/tests.txt" 2>&1
"$python_bin" -m rtlviz gen examples/tiny/two_stage.sv --top two_stage \
    --out "$output/two_stage" --cache-dir .rtlviz/phase2-cache >"$output/two_stage.json"
pid_rtl="$HOME/rtlviz/examples/pyrpl_src/pyrpl/fpga/rtl"
"$python_bin" -m rtlviz gen "$pid_rtl/red_pitaya_pid_block.v" \
    "$pid_rtl/red_pitaya_filter_block.v" "$pid_rtl/red_pitaya_lpf_block.v" \
    --top red_pitaya_pid_block --out "$output/pid" \
    --cache-dir .rtlviz/phase2-cache >"$output/pid.json"
# Save complete bytes, regenerate, compare. Source links still need human review.
for design in two_stage pid; do
    find "$output/$design" -type f ! -name '.generation.lock' -print0 |
        sort -z | xargs -0 sha256sum >"$output/$design.before.sha256"
done
"$python_bin" -m rtlviz gen examples/tiny/two_stage.sv --top two_stage \
    --out "$output/two_stage" --cache-dir .rtlviz/phase2-cache >"$output/two_stage-repeat.json"
"$python_bin" -m rtlviz gen "$pid_rtl/red_pitaya_pid_block.v" \
    "$pid_rtl/red_pitaya_filter_block.v" "$pid_rtl/red_pitaya_lpf_block.v" \
    --top red_pitaya_pid_block --out "$output/pid" \
    --cache-dir .rtlviz/phase2-cache >"$output/pid-repeat.json"
sha256sum -c "$output/two_stage.before.sha256" >"$output/two_stage-stability.txt"
sha256sum -c "$output/pid.before.sha256" >"$output/pid-stability.txt"
