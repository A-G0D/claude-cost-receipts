// WCAG contrast of white fg-1..5 over fill-1..4 over pane materials, per wallpaper backdrop.
// Backdrop-blur averages colours, so a flat colour is a valid bound.
// Run: node tools/contrast.mjs   (markdown table on stdout)
import { readFileSync } from 'node:fs';
import { pathToFileURL } from 'node:url';

const TOKENS = new URL('../tokens/tokens.json', import.meta.url);

export const BACKDROPS = {
  white: [255, 255, 255],
  gray128: [128, 128, 128],
  black: [0, 0, 0],
  sky: [200, 220, 255],
};
export const PANES = ['pane-sidebar', 'pane-main', 'mat-float'];
export const FILLS = ['fill-1', 'fill-2', 'fill-3', 'fill-4'];
export const FGS = ['fg-1', 'fg-2', 'fg-3', 'fg-4', 'fg-5'];
// Body text (fg-1..3) needs 4.5:1; fg-4/5 (non-text, disabled) need 3:1.
export const minFor = (fg) => (/^fg-[1-3]$/.test(fg) ? 4.5 : 3);

// DTCG colour -> { rgb: [0..255] per channel, alpha }
export function toRgba(t) {
  const { components: [r, g, b], alpha } = t.$value;
  return { rgb: [r * 255, g * 255, b * 255], alpha };
}

// Source-over of a translucent colour onto an opaque rgb.
export function over({ rgb, alpha }, below) {
  return rgb.map((c, i) => c * alpha + below[i] * (1 - alpha));
}

const lum = (rgb) => {
  const [r, g, b] = rgb.map((c) => {
    const s = c / 255;
    return s <= 0.04045 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
};

export function contrast(a, b) {
  const [hi, lo] = [lum(a), lum(b)].sort((x, y) => y - x);
  return (hi + 0.05) / (lo + 0.05);
}

// Backdrop -> pane -> fill -> fg. Returns the fg-text-on-surface ratio.
export function ratio(backdrop, pane, fill, fg) {
  const surface = over(fill, over(pane, backdrop));
  const text = over(fg, surface);
  return contrast(text, surface);
}

// Smallest pane alpha (pane.rgb kept) so fg over fill over pane over backdrop reaches `need`.
// null if unreachable even at alpha 1. shortcut: assumes ratio is monotone in pane alpha (true for dark panes under light fg), binary search is not verified for light panes.
export function minPaneAlpha({ pane, backdrop, fill, fg, need }) {
  const at = (a) => ratio(backdrop, { rgb: pane.rgb, alpha: a }, fill, fg);
  if (at(1) < need) return null;
  if (at(0) >= need) return 0;
  let lo = 0;
  let hi = 1;
  for (let i = 0; i < 60; i++) {
    const mid = (lo + hi) / 2;
    if (at(mid) >= need) hi = mid;
    else lo = mid;
  }
  return hi;
}

// Per pane and fill: min alpha so fg-1..3 reach 4.5:1 over white and sky. worst = max over fills.
export function solveRows(tokens) {
  const c = (name) => toRgba(tokens.color[name]);
  const fgs = ['fg-1', 'fg-2', 'fg-3'];
  const bds = ['white', 'sky'];
  return PANES.map((pane) => {
    const perFill = Object.fromEntries(
      FILLS.map((fill) => {
        const all = fgs.flatMap((fg) =>
          bds.map((bd) => minPaneAlpha({ pane: c(pane), backdrop: BACKDROPS[bd], fill: c(fill), fg: c(fg), need: 4.5 })),
        );
        return [fill, all.includes(null) ? null : Math.max(...all)];
      }),
    );
    const all = Object.values(perFill);
    const worst = all.includes(null) ? null : Math.max(...all);
    return { pane, current: c(pane).alpha, perFill, worst };
  });
}

export function solveMarkdown(rows) {
  const f = (a) => (a === null ? 'impossible' : a.toFixed(3));
  const head = `| pane | current alpha | ${FILLS.map((x) => `${x} min`).join(' | ')} | worst |`;
  const sep = `|${'---|'.repeat(FILLS.length + 3)}`;
  const body = rows.map((r) => `| ${r.pane} | ${r.current} | ${FILLS.map((x) => f(r.perFill[x])).join(' | ')} | ${f(r.worst)} |`);
  return [head, sep, ...body].join('\n');
}

// colors: a DTCG colour map (tokens.color or tokens.modes.light.color).
export function evaluate(colors) {
  const c = (name) => toRgba(colors[name]);
  const rows = [];
  for (const pane of PANES) {
    for (const fill of FILLS) {
      for (const fg of FGS) {
        const ratios = Object.fromEntries(
          Object.entries(BACKDROPS).map(([k, bd]) => [k, ratio(bd, c(pane), c(fill), c(fg))]),
        );
        const min = minFor(fg);
        rows.push({ pane, fill, fg, min, ratios, fails: Object.keys(BACKDROPS).filter((k) => ratios[k] < min) });
      }
    }
  }
  return rows;
}

export function toMarkdown(rows) {
  const keys = Object.keys(BACKDROPS);
  const head = `| pane | fill | fg | need | ${keys.join(' | ')} | fails on |`;
  const sep = `|${'---|'.repeat(keys.length + 5)}`;
  const body = rows.map((r) => {
    const cells = keys.map((k) => (r.ratios[k] < r.min ? `${r.ratios[k].toFixed(2)}!` : r.ratios[k].toFixed(2)));
    return `| ${r.pane} | ${r.fill} | ${r.fg} | ${r.min}:1 | ${cells.join(' | ')} | ${r.fails.join(', ') || '-'} |`;
  });
  return [head, sep, ...body].join('\n');
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  const tokens = JSON.parse(readFileSync(TOKENS, 'utf8'));
  if (process.argv.includes('--solve')) {
    console.log(solveMarkdown(solveRows(tokens)));
    process.exit(0);
  }
  for (const [mode, colors] of [['dark', tokens.color], ['light', tokens.modes.light.color]]) {
    const rows = evaluate(colors);
    console.log(`## ${mode}\n`);
    console.log(toMarkdown(rows));
    const failing = rows.filter((r) => r.fails.length);
    console.log(`\nflagged ${failing.length}/${rows.length} combinations (! = below need)\n`);
  }
}
