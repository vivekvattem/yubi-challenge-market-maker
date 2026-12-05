import test from 'node:test';
import assert from 'node:assert/strict';
import { formatSigned, clampIndex, computeDomain, makeLinePath } from '../utils.mjs';

const tokens = path => path.match(/[ML]|-?\d+(?:\.\d+)?(?:e[+-]?\d+)?/gi) ?? [];

test('signed metrics distinguish gains, losses, zero and missing values', () => {
  assert.equal(formatSigned(1.234), '+1.23');
  assert.equal(formatSigned(-1.234), '−1.23');
  assert.equal(formatSigned(0), '0.00');
  assert.equal(formatSigned(-0), '0.00');
  assert.equal(formatSigned(2.5, 1), '+2.5');
  for (const missing of [null, undefined, NaN, Infinity, -Infinity]) {
    assert.equal(formatSigned(missing), '—');
  }
});

test('playback index stays within available frames including an empty replay', () => {
  assert.equal(clampIndex(-10, 8), 0);
  assert.equal(clampIndex(4, 8), 4);
  assert.equal(clampIndex(80, 8), 7);
  assert.equal(clampIndex(3, 1), 0);
  assert.equal(clampIndex(5, 0), 0);
});

test('chart domains pad signed data and remain finite for flat and missing series', () => {
  const signed = computeDomain([-4, 8], .25);
  assert.deepEqual(signed, [-7, 11]);
  for (const values of [[5, 5], [0, 0], [-3, -3], [], [null, NaN, Infinity, -Infinity]]) {
    const [low, high] = computeDomain(values);
    assert.ok(Number.isFinite(low) && Number.isFinite(high));
    assert.ok(low < high);
    for (const value of values.filter(Number.isFinite)) {
      assert.ok(value >= low && value <= high);
    }
  }
  assert.deepEqual(computeDomain([null, NaN, Infinity, 2, 4]), computeDomain([2, 4]));
});

test('line geometry uses a shared supplied scale for economic comparisons', () => {
  const diagonal = tokens(makeLinePath([0, 1, 2], 100, 80, [0, 2])).map(token => /^[ML]$/.test(token) ? token : Number(token));
  assert.deepEqual(diagonal, ['M', 0, 80, 'L', 50, 40, 'L', 100, 0]);
  const low = tokens(makeLinePath([0, 0], 100, 80, [0, 2])).map(token => /^[ML]$/.test(token) ? token : Number(token));
  assert.deepEqual(low, ['M', 0, 80, 'L', 100, 80]);
});

test('missing chart observations break paths instead of inventing connecting prices', () => {
  const path = makeLinePath([0, null, 2], 100, 80, [0, 2]);
  const coordinates = tokens(path).map(token => /^[ML]$/.test(token) ? token : Number(token));
  assert.deepEqual(coordinates, ['M', 0, 80, 'M', 100, 0]);
  assert.equal(makeLinePath([null, NaN], 100, 80), '');
  assert.equal(makeLinePath([], 100, 80), '');
  assert.ok(!/NaN|Infinity/.test(makeLinePath([5, 5], 100, 80)));
});
