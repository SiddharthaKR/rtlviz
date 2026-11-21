"""Backend-owned edit refresh requests for a thin one-shot editor client.

The editor debounces and cancels processes. Python decides compilation inputs,
scope and publication directories. A fast standalone view cannot overwrite a
full-design page/index or pretend to inherit the edited instance's parameters.
"""
from pathlib import Path

from .config import ConfigError
from .frontend import digest
from .index import resolve_design


def edit_refresh_plan(index, *, edited_file, module, files, top, out_dir, stubs=(), xilinx=False):
    edited = Path(edited_file).resolve()
    definitions = index.definitions.get(module, [])
    matching = [d for d in definitions if Path(d['file']).resolve() == edited]
    if len(matching) != 1:
        raise ConfigError(f'{edited}:0: edited module {module} must have one declaration in this file')
    unit = Path(matching[0]['unit'])
    local, missing = resolve_design(index, [unit], top=module, stubs=stubs, xilinx=xilinx)
    return dict(fast=dict(files=list(map(str, local)), top=module, scope='standalone',
                         out_dir=str(Path(out_dir) / 'edited' / digest([str(edited), module])[:16]),
                         missing_modules=missing,
                         label='standalone edited module (defaults or explicit standalone_params)'),
                full=dict(files=list(map(str, files)), top=top, scope='full', out_dir=str(out_dir)),
                debounce_ms=500)
