# Connector v0 — `seamd`  (owner: track unify; objections → OBJECTIONS.md)
Status: v0 spec, unimplemented, LOW PRIORITY (iter8 pessimist 12: zero importers of seam libs; build only when a second project actually needs the broker). CAS (`~/.seam/cas`) and budget-based attenuation are RETIRED per PROTOCOL v0.2.

One per-user broker daemon (launchd, `~/.seam/seamd.sock`, mode 0600). Every project talks to it instead of to each other.

- **Inward:** projects/agents connect over the socket speaking PROTOCOL.md (Seam). Libraries: TS (`@seam/client`), Swift (`SeamClient`), Python (`seam-client`), Rust crate. All thin; the wire spec is the contract.
- **Outward (optional until T1 shows need):** exposes itself as a stdio MCP server (`seamd mcp`) with only 3 meta-tools (`tools.search`, `tools.describe`, `tools.call`) so any MCP host (Claude Code, Codex) pays ~1 tool of schema tokens, not N.
- **Registry:** providers (local-graph-backend, voice-agent bridge, cad-agent, tandem server…) register `{name, summary, schema, schemaHash}` at connect time.
- **State:** `~/.seam/events/<task>.ndjson` (append-only, seq), `~/.seam/cas/<sha256>` (blobs, GC by refcount/age), `~/.seam/caps/` (root key in Keychain — owner-run only).
- **Auth:** root Biscuit minted by owner once; `seamd` attenuates per client/project (peer cred only identifies, never authorizes). No tokens in `mcp.json` files.
- **Adapters (don't rebuild):** existing JSON-RPC NDJSON servers (local-graph-backend) are wrapped, not rewritten; stdio JSONL helpers (boop/voice-agent) get a 50-line shim.

## Build order
1. Rust or TS core: framing, envelope, event log, CAS (reference impl + conformance transcripts). 2. `seamd mcp` meta-tools. 3. Biscuit attenuation. 4. Adapters.
Candidate: extend local-graph-backend (already unix-socket NDJSON + Biscuit + MCP shim) rather than a new daemon — decide after T3.
Open: implementation language — TS (shared with tandem, fastest) vs Rust (matches local-graph-backend). Default TS for v0 reference; revisit after measurement.
