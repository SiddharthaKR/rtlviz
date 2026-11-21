# Phase 9 implementation plan

User specification: PLAN.md Phase 9 and sections 6, 8, 9, 10, plus the
2026-11-21 P9 request. Implement inline; no commits or dependency installs.

- Add tests first for compact fidelity/disclosures, bounded responses, tool
  registration, in-process and stdio calls, freshness and structural traversal.
- Add compact.py as a projection of Python fact dictionaries. Preserve the
  CLI JSON envelope. Limit MCP text to 8,000 characters (4 chars/token), with
  explicit omissions and query-narrowing guidance.
- Add structural.py: inspect IR wiring and known operator/register relations,
  lazily open hierarchy, expose opaque boundaries without claiming dependencies
  inside them. Never invoke port-to-port timing for structural queries.
- Add agent_api.py: prepare config/index/frontend inputs with existing APIs;
  reuse generate inventory, query, register_map, lint and analyze_fsm. Retain
  successful requested projections with revision metadata for stale replies.
- Add mcp_server.py using installed FastMCP, direct Python calls and protocol-only
  stdout. Reserve an explicit unregistered facts-diff hook for P14.
- Add minimal CLI compact switches and document exact WSL review commands,
  client configuration, PyRPL acceptance and unobserved runtime risks.

Verification here is static only, as instructed. WSL reviewer runs backend and
extension suites. No RTL edits: reuse existing accepted RTL fixtures and add a
self-contained JSON IR fixture under backend/tests/fixtures/phase9.
