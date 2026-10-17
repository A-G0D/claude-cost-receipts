// node tools/a11y_check.mjs: contrast of fg-1..4 over opaque a11y panes (tokens.json `a11y`) x fills, using contrast.mjs math.
// Opaque panes make the backdrop irrelevant. Dark = tandem-dark base fg/fill, light = modes.light. contrast-more fg/line override base.
import { readFileSync } from 'node:fs';
import { ratio, toRgba, minFor } from './contrast.mjs';
const T = JSON.parse(readFileSync(new URL('../tokens/tokens.json', import.meta.url), 'utf8'));
const hexRgb = (t) => ({ rgb: t.$value.components.map((c) => c * 255), alpha: 1 });
let bad = 0;
for (const [theme, base] of [['dark', T.color], ['light', { ...T.color, ...T.modes.light.color }]]) {
  for (const mode of ['base', 'contrast-more']) {
    const col = { ...base, ...(mode === 'base' ? {} : T.a11y['contrast-more'][theme]) };
    for (const pane of ['pane-main', 'pane-sidebar', 'mat-float']) {
      const p = hexRgb(T.a11y['reduced-transparency'][theme][pane]);
      for (const fg of ['fg-1', 'fg-2', 'fg-3', 'fg-4']) {
        const worst = Math.min(...['fill-1', 'fill-2', 'fill-3', 'fill-4'].map((f) => ratio([0, 0, 0], p, toRgba(col[f]), toRgba(col[fg]))));
        const need = minFor(fg), ok = worst >= need;
        if (!ok) bad++;
        console.log(`${theme.padEnd(5)} ${mode.padEnd(13)} ${pane.padEnd(12)} ${fg} worst ${worst.toFixed(2)} need ${need} ${ok ? 'ok' : 'FAIL'}${worst < 4.5 && fg === 'fg-4' ? ' (<4.5)' : ''}`);
      }
    }
  }
}
console.log(bad ? `${bad} FAIL` : 'all pass');
process.exit(bad ? 1 : 0);
