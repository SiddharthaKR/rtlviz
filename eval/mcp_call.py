"""Minimal MCP stdio client: mcp_call.py list | mcp_call.py <tool> '<json arguments>'"""
import json, subprocess, sys
reqs = [dict(jsonrpc='2.0', id=1, method='initialize', params=dict(protocolVersion='2025-06-18', capabilities={},
             clientInfo=dict(name='mcp_call', version='0'))), dict(jsonrpc='2.0', method='notifications/initialized')]
if sys.argv[1] == 'list':
    reqs.append(dict(jsonrpc='2.0', id=2, method='tools/list'))
else:
    reqs.append(dict(jsonrpc='2.0', id=2, method='tools/call',
                     params=dict(name=sys.argv[1], arguments=json.loads(sys.argv[2] if len(sys.argv) > 2 else '{}'))))
run = subprocess.run([sys.executable, '-m', 'rtlviz.mcp_server'], input=''.join(json.dumps(r) + '\n' for r in reqs),
                     capture_output=True, text=True, timeout=900)
resp = [json.loads(l) for l in run.stdout.splitlines() if l.strip()][-1]
if sys.argv[1] == 'list':
    for t in resp['result']['tools']:
        print(f"{t['name']}: {t['description']}\n  args: {', '.join(t['inputSchema']['properties'])}")
else:
    r = resp.get('result', {})
    print(('ERROR: ' if r.get('isError') else '') + '\n'.join(c['text'] for c in r.get('content', [])) if r else resp)
