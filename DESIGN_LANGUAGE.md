# Design Language v0 — "Monoglass"  (owner: track unify; objections → OBJECTIONS.md)
Status: v0 draft, derived from VERIFIED tandem-studio `packages/ui-kit/src/tokens.css` + boop `ui/DESIGN.md`. Not yet screenshot-verified.

## Principles
1. Monochrome. Color is information only: diff add/del, one muted accent (violet `#8B7CF0`), status. Never decoration.
2. Glass = real translucency over a real wallpaper photo (blur 20–24px, saturate 1.4), a 1px top rim, hairline borders. One material per layer.
3. No AI tells: no sparkles, gradient icon tiles, glows, uppercase tracking labels, emoji, saturated primaries, avatar/badge clutter.
4. Density: 13px UI, 14px chat, 28px rows. Quiet; motion only to explain state change.
5. One source of truth: `tokens.json` (W3C DTCG format), compiled to `tokens.css` and `DesignTokens.swift`. Hand-copied token files are forbidden (current drift: tokens.css vs DesignTokens.swift vs Theme.swift).
6. Every project ships a `DESIGN.md` that cites this file and lists only its deviations; UI verified by screenshot against a reference.

## Tokens (names are normative; values from tandem-dark)
- Type: Inter Variable / JetBrains Mono. `text.micro 11 · meta 12 · ui 13 · chat 14 · input 15`; line-height ui 16, chat 22, code 21.
- Space: 2 4 6 8 10 12 16 20 24 32 48. Radius: xs3 sm6 md8 lg12 xl16 pill999.
- Foreground: `fg.1..5` = white at .93 .78 .58 .48 .28. Fill: `fill.1..4` = white .04 .06 .09 .12. Line: `.07 / .12 / .22(focus)`.
- Material: `pane.sidebar rgb(24 24 26/.72)`, `pane.main rgb(22 24 23/.52)`, `mat.float rgb(28 29 30/.72)`; blur `24px sat1.4`; rim `inset 0 1px 0 white/.06`.
- Semantic color: `accent #8B7CF0`, `add #5CC9A5`, `del #E5666E`. Nothing else.
- Motion: ease-out `cubic-bezier(.16,1,.3,1)`; durations 120/160/240/480ms.
- Light theme: UNDEFINED in v0 (tandem has multi-theme; unify must define the same variable set per theme).

## Agent-UI primitives (cross-runtime, map 1:1 to protocol intents)
`Approval` (approve/deny/always, shows capability being granted) · `DiffView` · `ToolCall` (collapsed 1-line, expands) · `Stream` (token stream with resume cursor) · `Artifact` (hash chip → opens blob) · `StatusLine`.
Each primitive has a React and SwiftUI implementation driven by the same token names and the same protocol event (see PROTOCOL.md `ui.*`).

## Open questions (to test)
- Does a DTCG→CSS+Swift generator beat just making Swift import tokens.css? (test: generate both, diff against current values.)
- Light/accessibility contrast: white-alpha text over translucent panes needs measured contrast ≥4.5:1 on worst wallpaper — UNTESTED.
