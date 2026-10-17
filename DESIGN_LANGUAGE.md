# Design Language v0 — "Monoglass"  (owner: track unify; objections → OBJECTIONS.md)
Status: v0.1 (iter8: light theme + contrast rule), derived from VERIFIED tandem-studio `packages/ui-kit/src/tokens.css` + boop `ui/DESIGN.md`. Not yet screenshot-verified.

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
- Light theme (iter13): `tokens.json` `modes.light` is generated from tandem-light (`tools/sync_light.py`; tandem DESIGN.md:141 is normative, refuter research/41), CSS `:root[data-theme="light"]`, Swift `DesignTokensLight`; `token_drift.py` vs tandem = 0/78. It misses the 4.5:1 policy at the measured places pinned in `tokens/build.test.mjs` (fg-1/2 on pane-main/sidebar .45/.55 over bright backdrops -> patches/tandem-pane-alpha.diff; fg-3 .56 marginal incl. opaque a11y panes 4.44-4.50; `add` on white). Fix by changing tandem and re-syncing, never by diverging here. (The earlier contrast-derived unify light, iter8, is superseded.)
- Contrast rule (MEASURED, research/09-contrast.md): dark theme with translucent panes FAILS 4.5:1 for fg.1-3 over bright wallpapers (pane.main over white: fg.1 = 3.16). Solved minimum pane alpha for fg.1-3 >=4.5 on white/sky over fill.1-4: sidebar .92, main .92, float .94 (worst: float+fill.4). Real-wallpaper test (research/18; n=10 raw macOS photos, flat-region bound): UNDIMMED photos need pane alpha ~.82-.85 (v1 fill-2-only floor .86 was TOO LOW: v3 per-pixel model over fill-1..4 with dim-after-blur gives .90-.92 for undimmed photos, forest-dark .76, stone .45, fog-light .99; research/18 v3); .94 only for pure white. But tandem dims its wallpaper (`brightness(.42)` dark, .98 light), so the rule is per shipped wallpaper x theme, not a constant: tandem-dark/forest `pane-main` .52 needs ~.76 when text sits on fill-4 (~.60 on fill-2) (fails), sidebar .72 needs ~.77 (fails); tandem-cursor/stone passes (needs ~.40 vs .40/.60, zero margin on main); the model reproduces tandem's real stack (wallpaper layer blur(32px) saturate(.9) brightness(dim), then pane blur(24px) saturate(1.4)) and matches headless Chrome to <=1.2% max-luminance (tools/chrome_check.py, research/24); tandem-light/fog needs ~.99 vs real .45/.55 (FAILS; effectively opaque -> light theme should not be photo-glass). In dark, fg.1-2 pass at the shipped alphas; the floors are driven by fg.3/fg.4 (icons, metadata, labels: real worst-pixel 3.1-4.5:1, research/26). Policy call: hold them to 4.5 (raise pane alpha ~.76 or fg.3 .58->.69, fg.4 still short) or to 3:1 (WCAG 1.4.11 for icons) with 4.5 on fg.1-2 only. Tandem sidebar/main panes are unblurred (no backdrop-filter), mat-float/field are not modeled. Normative: every shipped wallpaper x theme must pass fg.1-2 >= 4.5:1 and fg.3 >= 4.5:1 body-use via `unify/tools/wallpaper_contrast.py`; if it can't, raise pane alpha or dim the wallpaper. `fg.5` (.28) is decorative-only, never text.
- A11y modes (iter12, from tandem-studio tokens.css:127-134, now in tokens.json `a11y`): `prefers-reduced-transparency` => opaque panes (no wallpaper dependence, contrast floors then trivially met); `prefers-contrast: more` => fg-3 .72, fg-4 .62, line .16. Emitted as @media blocks in dist/tokens.css; Swift: DesignTokensContrastMore{Dark,Light} / DesignTokensReducedTransparency{Dark,Light} enums (swiftc -parse ok; not wired into an app). Not contrast-validated by tools/contrast.mjs.

## Agent-UI primitives (cross-runtime, map 1:1 to protocol intents)
`Approval` (approve/deny/always, shows capability being granted) · `DiffView` · `ToolCall` (collapsed 1-line, expands) · `Stream` (token stream with resume cursor) · `Artifact` (hash chip → opens blob; EXPERIMENTAL, backing CAS retired in Seam v0.2) · `StatusLine`.
Each primitive has a React and SwiftUI implementation driven by the same token names and the same protocol event (see PROTOCOL.md `ui.*`).

## Open questions (to test)
- Does a DTCG→CSS+Swift generator beat just making Swift import tokens.css? (test: generate both, diff against current values.)
- Light/accessibility contrast: MEASURED iter8 (see Contrast rule). Still UNTESTED on real wallpaper photos (flat-color bound only).

- Iter8 caveat: the contrast floors are driven by which fill sits behind the text (fill.4 hover/selected is worst). Prefer fg.1/fg.2 only on fill.3-4; fg.3 on fill.1-2.
