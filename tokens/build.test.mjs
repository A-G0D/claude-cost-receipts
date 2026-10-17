// Asserts generated CSS custom properties equal the tandem-dark values in tandem-studio tokens.css.
// Run: node --test tokens/
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { homedir } from 'node:os';
import { generateCss, generateSwift } from './build.mjs';
import { BACKDROPS, PANES, FILLS, minFor, ratio, contrast, toRgba } from '../tools/contrast.mjs';

const SRC = process.env.TOKENS_SRC ?? `${homedir()}/tandem-studio/packages/ui-kit/src/tokens.css`;
const tokens = JSON.parse(readFileSync(new URL('./tokens.json', import.meta.url), 'utf8'));

// Declarations of a block body, comments stripped.
const decls = (text) =>
  Object.fromEntries([...text.replace(/\/\*[\s\S]*?\*\//g, '').matchAll(/--([a-z0-9-]+)\s*:\s*([^;]+);/g)]
    .map((m) => [m[1], m[2].trim()]));

// Canonical key so equal colours written differently (".10" vs "0.1", hex case) compare equal.
function norm(v) {
  let m;
  if ((m = v.match(/^var\(--([a-z0-9-]+)\)$/))) return `var:${m[1]}`;
  if ((m = v.match(/^#([0-9a-f]{6})$/i))) {
    const [r, g, b] = [0, 2, 4].map((i) => parseInt(m[1].slice(i, i + 2), 16));
    return `rgba(${r},${g},${b},1)`;
  }
  if ((m = v.match(/^rgb\(\s*(\d+)\s+(\d+)\s+(\d+)\s*\/\s*([\d.]+)\s*\)$/))) {
    return `rgba(${m[1]},${m[2]},${m[3]},${Number(m[4])})`;
  }
  return `raw:${v.replace(/\s+/g, ' ')}`;
}

test('generated CSS matches tandem-dark source values for every token', () => {
  const src = readFileSync(SRC, 'utf8');
  const start = src.indexOf('root[data-theme="tandem-dark"]');
  assert.notEqual(start, -1, `tandem-dark block not found in ${SRC}`);
  const body = src.slice(src.indexOf('{', start) + 1, src.indexOf('}', start));
  const want = decls(body);
  const got = decls(generateCss(tokens).split(':root[data-theme="light"]')[0]);

  const report = [];
  for (const k of new Set([...Object.keys(want), ...Object.keys(got)])) {
    if (!(k in got)) report.push(`MISSING  --${k}: source "${want[k]}"`);
    else if (!(k in want)) report.push(`EXTRA    --${k}: generated "${got[k]}"`);
    else if (norm(want[k]) !== norm(got[k])) report.push(`DIFF     --${k}: source "${want[k]}" generated "${got[k]}"`);
  }
  assert.deepEqual(report, [], `\n${report.join('\n')}\n`);
  assert.equal(Object.keys(got).length, Object.keys(want).length);
});

test('generated Swift declares every token', () => {
  const swift = generateSwift(tokens);
  for (const k of Object.keys(tokens.color)) {
    const name = k.replace(/-(\w)/g, (_, c) => c.toUpperCase());
    assert.match(swift, new RegExp(`static let ${name} = `), `missing ${name}`);
  }
  assert.match(swift, /enum DesignTokensLight \{/);
});

test('light theme has every dark token name, in CSS and Swift', () => {
  const light = tokens.modes.light.color;
  const lightCss = decls(generateCss(tokens).split(':root[data-theme="light"]')[1]);
  const lightSwift = generateSwift(tokens).split('enum DesignTokensLight')[1];
  for (const k of Object.keys(tokens.color)) {
    assert.ok(k in light, `light missing ${k}`);
    assert.ok(k in lightCss, `light CSS missing --${k}`);
    assert.match(lightSwift, new RegExp(`static let ${k.replace(/-(\w)/g, (_, c) => c.toUpperCase())} = `));
  }
  assert.equal(Object.keys(lightCss).length, Object.keys(tokens.color).length);
});

// Same WCAG math and thresholds as tools/contrast.mjs (minFor, BACKDROPS, PANES, FILLS).
const WHITE = [255, 255, 255];
const L = tokens.modes.light.color;

// Light = tandem-light verbatim (research/41: tandem DESIGN.md:141 is normative). It misses the 4.5:1 policy in the places listed here;
// these tests pin the EXACT failing set so a regression or an (unrecorded) fix both break the build. Remove entries when tandem is fixed.
// fg-1/2 on pane-main/sidebar: alpha .45/.55 too low over bright backdrops (patches/tandem-pane-alpha.diff raises light panes to .62); fg-3 .56 marginal; add #1F9D74 on white <4.5.
const KNOWN_LIGHT_FG = ['fg-1 pane-main', 'fg-1 pane-sidebar', 'fg-2 pane-main', 'fg-2 pane-sidebar', 'fg-3 mat-float', 'fg-3 pane-main', 'fg-3 pane-sidebar'], KNOWN_LIGHT_WHITE = ['add'], KNOWN_LIGHT_FG_CELLS = 42;
const fails = (tuples) => [...new Set(tuples)].sort();

test('light fg-1..3 policy misses are exactly the known set', () => {
  const bad = [];
  for (const pane of PANES) for (const fill of FILLS) for (const fg of ['fg-1', 'fg-2', 'fg-3']) for (const bd of Object.keys(BACKDROPS))
    if (ratio(BACKDROPS[bd], toRgba(L[pane]), toRgba(L[fill]), toRgba(L[fg])) < minFor(fg)) bad.push(`${fg} ${pane}/${fill}/${bd}`);
  assert.deepEqual(fails(bad.map((b) => b.split('/')[0])), KNOWN_LIGHT_FG);
  assert.equal(bad.length, KNOWN_LIGHT_FG_CELLS, 'failing (fg,pane,fill,backdrop) cells changed');  // catches a new fill/backdrop under a listed pane
});

test('light accent, add, del and badge-N-fg 4.5:1 on white: misses are exactly the known set', () => {
  const keys = ['accent', 'add', 'del', ...[1, 2, 3, 4, 5, 6].map((i) => `badge-${i}-fg`)];
  assert.deepEqual(keys.filter((k) => contrast(toRgba(L[k]).rgb, WHITE) < 4.5).sort(), KNOWN_LIGHT_WHITE);
});

test('a11y overrides emit @media blocks for both themes', () => {
  const css = generateCss(JSON.parse(readFileSync(new URL('./tokens.json', import.meta.url), 'utf8')));
  assert.match(css, /@media \(prefers-contrast: more\) \{\n {2}:root\[data-theme="tandem-dark"\] \{\n {4}--line: rgb\(255 255 255 \/ \.16\);/);
  assert.match(css, /@media \(prefers-reduced-transparency: reduce\)/);
});

test('a11y overrides emit Swift enums', () => {
  const sw = generateSwift(JSON.parse(readFileSync(new URL('./tokens.json', import.meta.url), 'utf8')));
  assert.match(sw, /enum DesignTokensContrastMoreDark \{\n {4}static let line = Color\(red: 1, green: 1, blue: 1, opacity: 0\.16\)/);
  assert.match(sw, /enum DesignTokensReducedTransparencyLight/);
});
