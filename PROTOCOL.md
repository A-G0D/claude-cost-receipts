# Protocol v0 — "Seam"  (owner: track unify; objections → OBJECTIONS.md)
Status: v0.1 (revised after refuter 04). Differentiator = **cost-aware calls** (§4 budgets + §3 CAS shared across Swift/TS/Rust/Python stacks); everything else is a profile of existing standards. Basis: research/02-protocols.md. Decision (INFERRED, refuter pending): **do not invent a new wire format.** Seam is a *profile* over JSON-RPC 2.0 + MCP 2026-07-28 types, adding only what they lack locally.

## Transport & framing
Unix domain socket, newline-delimited JSON (NDJSON, matches local-graph-backend today). One JSON-RPC 2.0 message per line. Peer identity = `LOCAL_PEERCRED` (uid/pid), never self-asserted.

## Envelope (every message, in `_meta.seam`)
`{ "id": ULID, "trace": W3C traceparent, "cap": <biscuit>, "seq": n }` — `id`/`trace` mandatory across all projects (today none share an ID scheme).

## Five additions to MCP semantics
1. **Lazy schemas — OPTIONAL, deferred.** Claude Code Tool Search / `defer_loading` already do this; build only if measured schema tokens >10% of first-call context (TASKS T1). Shape if needed: `tools/list` returns `{name, summary(≤80 chars), schemaHash, tokenCost}`; full schema via `schema/get {hash}`, cached by hash forever. Falls back to plain MCP for non-Seam clients.
2. **Resumable event log.** Each task/session emits `seq`-numbered events; `events/subscribe {from: seq}` replays then tails. (MCP 2026-07-28 removed SSE resume — verified.)
3. **Artifacts by hash.** Big outputs (> 2 KB) stored as `sha256` blobs; messages carry `{artifact: "sha256:…", bytes, preview}`. Clients fetch ranges via `artifact/read {hash, offset, limit}`.
4. **Cost-aware attenuable grants (the differentiator).** Biscuit grants; a delegate may only narrow (tool allowlist, path scope, expiry, **token/$ budget, max output bytes, model tier**). Broker enforces budget per call and reports spend in the event log. Security claim is deliberately modest: per-subagent attenuation + 0600 socket + secrets in Keychain; same-uid peer creds are NOT a trust boundary.
5. **UI intents.** Typed `ui.approve`, `ui.showDiff`, `ui.focus`, `ui.progress` events (see DESIGN_LANGUAGE primitives) instead of Markdown-in-text.

## Errors / cancel
JSON-RPC errors + `$/cancel {id}` (LSP-style). Every long call returns `{task}` handle; state via event log.

## Non-goals
Remote/internet transport (use A2A/MCP-HTTP via the broker), a new schema language (JSON Schema 2020-12 only), CRDTs in the control plane (use only for shared documents).

## Conformance (v0)
`unify/` ships `seam-conformance`: golden NDJSON transcripts per addition above. UNIMPLEMENTED at time of writing.
