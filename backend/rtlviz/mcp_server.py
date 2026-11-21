"""P9 stdio MCP server. Run with the WSL venv: python -m rtlviz.mcp_server.

A self-contained implementation of the MCP stdio transport (newline-delimited
JSON-RPC 2.0: initialize, tools/list, tools/call, ping). It does not depend on
the `mcp` package: the installed mcp 1.9.4 cannot import its server side with
the installed pydantic 2.14, and the environment is offline. stdout belongs
exclusively to the protocol. All backend output is redirected to stderr,
including on tool failures.
"""
import asyncio
from contextlib import redirect_stdout
from dataclasses import dataclass
import json
import sys
import traceback

from .agent_api import execute_bounded as execute
from .compact import cap_text, compact, page_text

SERVER_NAME = 'rtlviz'
SERVER_VERSION = '0.9'
PROTOCOL_VERSIONS = ('2025-06-18', '2025-03-26', '2024-11-05')
INSTRUCTIONS = (
    'Structural RTL facts with source references. All timing assumes reset is deasserted. '
    'Responses cap at 8000 characters, approximately 2000 tokens at 4 chars/token. '
    'Use files or config and top/module. Cone is structural only and crosses hierarchy; '
    'opaque boundary inputs are candidates, not proven dependencies. Narrow signal/depth '
    'when truncated. Path timing uses accepted P5a semantics. Deferred binding/condition '
    'features return unavailable rather than invented facts.')

ARGUMENTS = {
    'files': dict(type='array', items=dict(type='string'), description='RTL source files (repo-relative or absolute).'),
    'config': dict(type='string', description='rtlviz.yaml path instead of files.'),
    'top': dict(type='string', description='Top module.'),
    'module': dict(type='string', description='Module to analyse standalone.'),
    'signal': dict(type='string', description='Signal (hierarchical with dots allowed) for cone.'),
    'source': dict(type='string', description='Path start signal.'),
    'target': dict(type='string', description='Path end signal.'),
    'depth': dict(type='integer', default=32, description='Structural depth bound.'),
    'params': dict(type='object', additionalProperties=dict(type=['string', 'integer']),
                   description='Parameter overrides NAME: value.'),
    'frontend': dict(type='string', enum=['auto', 'slang', 'verilog']),
    'require_fresh': dict(type='boolean', default=False),
    'require_complete': dict(type='boolean', default=False),
    'timeout': dict(type='number', default=30),
    'instance_path': dict(type='string', description='Full-design instance path.'),
    'tool': dict(type='string', default='auto', description='Linter: auto/verilator/iverilog.'),
    'limit': dict(type='integer', default=10, description='Maximum lint diagnostics.'),
    'offset': dict(type='integer', default=0, description='Line offset for the next page of a truncated response.'),
}
DEFAULTS = {k: v.get('default') for k, v in ARGUMENTS.items()}


class ToolError(Exception):
    """A located tool failure, returned to clients as isError content."""


@dataclass
class Tool:
    name: str
    description: str
    handler: object
    input_schema: dict


@dataclass
class TextContent:
    text: str
    type: str = 'text'


class Server:
    def __init__(self, name, instructions):
        self.name, self.instructions, self.tools = name, instructions, {}

    def tool(self, name, description, handler, input_schema):
        self.tools[name] = Tool(name, description, handler, input_schema)

    async def list_tools(self):
        return list(self.tools.values())

    async def call_tool(self, name, arguments):
        if name not in self.tools:
            raise ToolError(f'unknown tool: {name}')
        text = self.tools[name].handler(**(arguments or {}))
        return [TextContent(text)]


mcp = Server(SERVER_NAME, INSTRUCTIONS)


def _register(name, operation, description):
    def handler(**arguments):
        unknown = sorted(set(arguments) - set(ARGUMENTS))
        if unknown:
            raise ToolError(f'{name}: unknown argument(s): {", ".join(unknown)}')
        options = {**DEFAULTS, **arguments}
        offset = int(options.pop('offset') or 0)
        with redirect_stdout(sys.stderr):
            facts = execute(operation, **options)
            try:
                text = page_text(compact(facts), offset)
            except ValueError as exc:
                raise ToolError(str(exc)) from exc
        if facts.get('error') or facts.get('status') == 'error':
            raise ToolError(text)
        return text
    mcp.tool(name, description, handler, dict(type='object', properties=ARGUMENTS, additionalProperties=False))


for _name, _operation, _description in [
    ('rtl_ports', 'ports', 'Ports, parameters and instances from elaborated IR; no timing analysis.'),
    ('rtl_cone', 'cone', 'Structural drivers across hierarchy for signal, bounded by depth; timing is withheld.'),
    ('rtl_path', 'path', 'Delay sets and kinds from source to target (from/to signals); conditions, enables, domains and alignment.'),
    ('rtl_regmap', 'regmap', 'Local and composed register map; inferred addressing and unresolved entries are disclosed.'),
    ('rtl_summary', 'summary', 'Module blocks, port-to-port timing summary and inventory warnings.'),
    ('rtl_lint', 'lint', 'Located lint diagnostics with context; tool auto/verilator/iverilog, limit default 10.'),
    ('rtl_fsm', 'fsm', 'Dedicated FSM states, transitions, counters and event timing.'),
    ('rtl_warnings', 'warnings', 'Structural fixed-point, width, combinational-loop and CDC diagnostics.')]:
    _register(_name, _operation, _description)


def register_facts_diff(handler, description, input_schema):
    """P14 integration hook for the facts-diff Python adapter."""
    mcp.tool('rtl_facts_diff', description, handler, input_schema)


FACTS_DIFF_ARGUMENTS = {
    'module': dict(type='string', description='Module or full-design instance path.'),
    'against': dict(type='string', default='HEAD', description='HEAD or a snapshot file path.'),
    'snapshot': dict(type='string', description='Explicit current snapshot file.'),
    'facts_dir': dict(type='string', default='.rtlviz/facts'),
    'scope': dict(type='string', enum=['full', 'subtree', 'standalone']),
    'boundary_root': dict(type='string'),
}


def _facts_diff(**arguments):
    """P14 facts diff: read-only, never re-elaborates (see facts_store.run_diff)."""
    from argparse import Namespace
    from pathlib import Path
    from .facts_store import run_diff
    unknown = sorted(set(arguments) - set(FACTS_DIFF_ARGUMENTS))
    if unknown or not arguments.get('module'):
        raise ToolError('rtl_facts_diff: requires module' + (f'; unknown argument(s): {", ".join(unknown)}' if unknown else ''))
    options = {**{k: v.get('default') for k, v in FACTS_DIFF_ARGUMENTS.items()}, **arguments}
    try:
        with redirect_stdout(sys.stderr):
            result = run_diff(Namespace(module=options['module'], against=options['against'],
                                        snapshot=Path(options['snapshot']) if options['snapshot'] else None,
                                        facts_dir=Path(options['facts_dir']), scope=options['scope'],
                                        boundary_root=options['boundary_root']))
    except (OSError, ValueError, KeyError) as exc:
        raise ToolError(str(exc)) from exc
    lines = [f"facts diff {result['identity'].get('instance_path')} "
             f"(scope {result['identity'].get('scope_mode')}); against {options['against']}"]
    lines += [f'- {line}' for line in result.get('human', [])] or ['- no RTL fact changes']
    lines += [f"skipped {s['fact']}: {s['reason']}" for s in result.get('skipped', [])]
    return cap_text('\n'.join(lines))


register_facts_diff(_facts_diff, 'P14 facts diff since HEAD or a snapshot: changed facts only, '
                    '"analysis refined" separately, skipped comparisons with reasons.',
                    dict(type='object', properties=FACTS_DIFF_ARGUMENTS, required=['module'],
                         additionalProperties=False))


def _result(request_id, result):
    return dict(jsonrpc='2.0', id=request_id, result=result)


def _error(request_id, code, message):
    return dict(jsonrpc='2.0', id=request_id, error=dict(code=code, message=message))


async def handle(message):
    """One JSON-RPC message → response dict, or None for notifications."""
    if not isinstance(message, dict) or message.get('jsonrpc') != '2.0':
        return _error(message.get('id') if isinstance(message, dict) else None, -32600, 'invalid request')
    method, request_id, params = message.get('method'), message.get('id'), message.get('params') or {}
    if request_id is None:
        return None  # notifications (initialized, cancelled, ...) need no reply
    if method == 'initialize':
        requested = params.get('protocolVersion')
        version = requested if requested in PROTOCOL_VERSIONS else PROTOCOL_VERSIONS[0]
        return _result(request_id, dict(protocolVersion=version, capabilities=dict(tools=dict(listChanged=False)),
                                        serverInfo=dict(name=SERVER_NAME, version=SERVER_VERSION),
                                        instructions=INSTRUCTIONS))
    if method == 'ping':
        return _result(request_id, {})
    if method == 'tools/list':
        return _result(request_id, dict(tools=[dict(name=t.name, description=t.description, inputSchema=t.input_schema)
                                               for t in await mcp.list_tools()]))
    if method == 'tools/call':
        name, arguments = params.get('name'), params.get('arguments') or {}
        try:
            content = await mcp.call_tool(name, arguments)  # sequential server; tools are synchronous
            return _result(request_id, dict(content=[dict(type='text', text=c.text) for c in content], isError=False))
        except ToolError as exc:
            return _result(request_id, dict(content=[dict(type='text', text=str(exc))], isError=True))
        except Exception as exc:  # never crash the server on one tool failure
            traceback.print_exc(file=sys.stderr)
            return _result(request_id, dict(content=[dict(type='text', text=f'{name}: internal error: {exc}')],
                                            isError=True))
    return _error(request_id, -32601, f'method not found: {method}')


def main():
    out = sys.stdout
    sys.stdout = sys.stderr  # nothing but protocol messages on the real stdout
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            message = json.loads(line)
        except json.JSONDecodeError:
            response = _error(None, -32700, 'parse error')
        else:
            response = asyncio.run(handle(message))
        if response is not None:
            out.write(json.dumps(response) + '\n')
            out.flush()


if __name__ == '__main__':
    main()
