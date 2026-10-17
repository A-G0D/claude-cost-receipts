// Asserts generated CSS custom properties equal the tandem-dark values in tandem-studio tokens.css.
// Run: node --test tokens/
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { homedir } from 'node:os';
import { generateCss, generateSwift } from './build.mjs';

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
  const got = decls(generateCss(tokens));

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
});
