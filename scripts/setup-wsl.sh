#!/usr/bin/env bash
set -euo pipefail
mkdir -p "$HOME/tools"
release_json=/tmp/rtlviz-oss-release.json
test -f "$release_json" || curl -fsSL https://api.github.com/repos/YosysHQ/oss-cad-suite-build/releases/latest -o "$release_json"
archive_url=$(python3 -c 'import json,sys; r=json.load(open(sys.argv[1])); print(next(a["browser_download_url"] for a in r["assets"] if "linux-x64" in a["name"]))' "$release_json")
archive_name=${archive_url##*/}
archive_path="$HOME/tools/$archive_name"
if [ ! -d "$HOME/tools/oss-cad-suite" ]; then
  curl -fL --retry 3 --continue-at - "$archive_url" -o "$archive_path"
  python3 - "$release_json" "$archive_path" <<'PY'
import hashlib, json, pathlib, sys
release = json.load(open(sys.argv[1]))
archive = pathlib.Path(sys.argv[2])
asset = next(a for a in release['assets'] if a['name'] == archive.name)
assert archive.stat().st_size == asset['size'], 'Archive size mismatch'
digest = asset.get('digest')
if digest and digest.startswith('sha256:'):
    h = hashlib.sha256()
    with archive.open('rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
    assert h.hexdigest() == digest.split(':', 1)[1], 'Archive hash mismatch'
    print('Verified SHA-256:', h.hexdigest())
else:
    print('Asset size verified; release API supplied no SHA-256 digest')
PY
  tar -xzf "$archive_path" -C "$HOME/tools"
fi
source_line='source ~/tools/oss-cad-suite/environment'
grep -Fqx "$source_line" "$HOME/.bashrc" || printf '\n%s\n' "$source_line" >> "$HOME/.bashrc"
set +u
source "$HOME/tools/oss-cad-suite/environment"
set -u
yosys -m slang -p 'help read_slang'
verilator --version
iverilog -V
/usr/bin/python3 -m venv "$HOME/rtlviz/.venv"
"$HOME/rtlviz/.venv/bin/python" --version
