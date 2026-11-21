# usage: sim.sh <tb.sv (windows-mounted path under /mnt/c/...)> <top>
source ~/tools/oss-cad-suite/environment >/dev/null 2>&1
cd ~/rtlviz && D=$(mktemp -d -p .rtlviz) && iverilog -g2012 -s "$2" -o $D/sim "$1" examples/tiny/two_stage.sv && vvp -n $D/sim; echo "exit=$?"
