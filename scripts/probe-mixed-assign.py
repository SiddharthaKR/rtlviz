"""Record whether installed slang can downgrade mixed assignment lowering errors."""
from pathlib import Path
import json
import subprocess

root = Path(__file__).resolve().parents[1]
out = root / 'docs/verification/mixed-assign-probe'
out.mkdir(parents=True, exist_ok=True)
results = []
for name, flags in [('default', []), ('compat-all', ['--compat', 'all']),
                    ('compat-vcs', ['--compat', 'vcs']), ('compat-mode', ['--compat-mode']),
                    ('suppress-warnings', ['--suppress-warnings', '*']),
                    ('no-error', ['-Wno-error']), ('no-warnings', ['-Wnone'])]:
    args = out / f'{name}.f'
    args.write_text('--keep-hierarchy\n--top mixed_assign\n--diag-option\n' +
                    ' '.join(flags) + '\n' + str(root / 'examples/tiny/mixed_assign.v') + '\n')
    command = ['yosys', '-Q', '-T', '-m', 'slang', '-p',
               f'read_slang -F {args}; hierarchy -check -top mixed_assign; proc; write_json {out / (name + ".json")}']
    run = subprocess.run(command, text=True, capture_output=True)
    log = run.stdout + run.stderr
    (out / f'{name}.log').write_text(log)
    results.append(dict(mode=name, flags=flags, exit_code=run.returncode,
                        errors=[line for line in log.splitlines() if 'ERROR:' in line]))
(out / 'results.json').write_text(json.dumps(results, indent=2))
print(json.dumps(results, indent=2))
