// Run: node --test tools/contrast.test.mjs
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { over, contrast, ratio, toRgba, minFor, minPaneAlpha, BACKDROPS } from './contrast.mjs';

const tokens = JSON.parse(readFileSync(new URL('../tokens/tokens.json', import.meta.url), 'utf8'));

test('white at 50% over black composites to 127.5', () => {
  assert.deepEqual(over({ rgb: [255, 255, 255], alpha: 0.5 }, [0, 0, 0]), [127.5, 127.5, 127.5]);
});

test('opaque top ignores backdrop; alpha 0 shows backdrop', () => {
  assert.deepEqual(over({ rgb: [10, 20, 30], alpha: 1 }, [200, 200, 200]), [10, 20, 30]);
  assert.deepEqual(over({ rgb: [10, 20, 30], alpha: 0 }, [200, 100, 50]), [200, 100, 50]);
});

test('contrast white/black is 21, symmetric, identical is 1', () => {
  assert.equal(Math.round(contrast([255, 255, 255], [0, 0, 0])), 21);
  assert.equal(contrast([0, 0, 0], [255, 255, 255]), contrast([255, 255, 255], [0, 0, 0]));
  assert.equal(contrast([99, 99, 99], [99, 99, 99]), 1);
});

test('token conversion scales 0..1 components to 0..255', () => {
  const { rgb, alpha } = toRgba(tokens.color['fg-2']);
  assert.deepEqual(rgb, [255, 255, 255]);
  assert.equal(alpha, 0.78);
});

test('mat-float fg-1 over pure black is about 14.5:1', () => {
  // fill-1 alpha 0 over black: fg-1 at 0.93 alpha over black still > 4.5:1
  const r = ratio([0, 0, 0], toRgba(tokens.color['mat-float']), toRgba(tokens.color['fill-1']), toRgba(tokens.color['fg-1']));
  assert.ok(r > 14 && r < 15, `got ${r}`);
});

test('thresholds: 4.5 for fg-1..3, 3 for fg-4..5', () => {
  assert.equal(minFor('fg-3'), 4.5);
  assert.equal(minFor('fg-4'), 3);
  assert.equal(minFor('fg-5'), 3);
  assert.deepEqual(Object.keys(BACKDROPS), ['white', 'gray128', 'black', 'sky']);
});

test('minPaneAlpha: alpha 1 returns itself when need equals its ratio; result meets need within 0.01', () => {
  const args = {
    pane: toRgba(tokens.color['pane-main']),
    backdrop: BACKDROPS.white,
    fill: toRgba(tokens.color['fill-2']),
    fg: toRgba(tokens.color['fg-1']),
  };
  const r1 = ratio(args.backdrop, { rgb: args.pane.rgb, alpha: 1 }, args.fill, args.fg);
  assert.ok(Math.abs(minPaneAlpha({ ...args, need: r1 }) - 1) < 1e-6);

  const a = minPaneAlpha({ ...args, need: 4.5 });
  const got = ratio(args.backdrop, { rgb: args.pane.rgb, alpha: a }, args.fill, args.fg);
  assert.ok(got >= 4.5 - 0.01, `alpha ${a} gives ${got}`);
  const below = ratio(args.backdrop, { rgb: args.pane.rgb, alpha: a - 0.01 }, args.fill, args.fg);
  assert.ok(below < 4.5, `alpha ${a} is not minimal`);
});

test('minPaneAlpha: null when unreachable even at alpha 1', () => {
  const r = minPaneAlpha({
    pane: { rgb: [255, 255, 255], alpha: 0 },
    backdrop: BACKDROPS.white,
    fill: toRgba(tokens.color['fill-2']),
    fg: toRgba(tokens.color['fg-3']),
    need: 21,
  });
  assert.equal(r, null);
});
