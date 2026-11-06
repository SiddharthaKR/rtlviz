"""Retry both whole-design readers on unchanged PyRPL with the active suite."""
import json
from pathlib import Path
from rtlviz.config import load_config, resolve_files
from rtlviz.frontend import elaborate, FrontendError, first_error, run

root = Path(__file__).resolve().parents[1]
config_path = root / 'examples/pyrpl.yaml'
config = load_config(config_path)
out = root / 'docs/verification/latest-suite'
out.mkdir(parents=True, exist_ok=True)
report = {'version': run(['yosys', '-V'], 30).stdout.strip(), 'results': {}}
for frontend in ('slang', 'verilog'):
    try:
        result = elaborate(resolve_files(config_path, config['files']), top=config['top'],
                           frontend=frontend, timeout=120, xilinx=True,
                           include_dirs=[config_path.parent / p for p in config['include_dirs']],
                           stubs=resolve_files(config_path, config['stubs']))
        report['results'][frontend] = {'ok': True, 'netlist': str(result.netlist)}
    except FrontendError as error:
        (out / f'{frontend}.log').write_text(str(error))
        report['results'][frontend] = {'ok': False, 'error': first_error(str(error))}
(out / 'results.json').write_text(json.dumps(report, indent=2))
print(json.dumps(report, indent=2))
