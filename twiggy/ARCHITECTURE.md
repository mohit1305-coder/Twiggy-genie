# Architecture
Web UI -> /api/chat (agent) -> MCP client -> /mcp -> core.py -> SQLite. External assistants use the same /mcp.

- Guardrails live in core.py, so every client gets them. Unknown allergen data counts as unsafe.
- Confirmation id: stored server-side, per user, 5 minute expiry, tied to the cart hash. A model cannot invent or reuse it.
- "Yes" gate: Genie cannot place in the same turn as a preview. External MCP clients must get consent themselves.
- Injection: only allow-listed fields reach the model; descriptions are never sent.
- Order status is derived from elapsed time, so no background worker is needed.
- Limits: chat history is in memory; one process; MCP tokens do not expire.
