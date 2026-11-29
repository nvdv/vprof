'use strict';

const assert = require('node:assert/strict');
const {describe, it} = require('node:test');
const commonModule = require('../common.js');

describe('Common module test suite', () => {
  it('Check shortenString', () => {
    assert.strictEqual(
      commonModule.shortenString('foobar', 6, true), 'foobar');
    assert.strictEqual(
      commonModule.shortenString('foobarfoobar', 10, true), '...rfoobar');
    assert.strictEqual(
      commonModule.shortenString('foobarfoobar', 10, false), 'foobarf...');
  });

  it('Check formatTimestamp', () => {
    let ts = Math.floor(new Date(2026, 4, 15, 9, 30, 45).getTime() / 1000);
    assert.strictEqual(commonModule.formatTimestamp(ts), '5/15/2026 9:30:45');
  });

  it('Check positionTooltip flips when overflowing viewport', () => {
    let styles = {};
    let tooltip = {
      node: () => ({offsetWidth: 200, offsetHeight: 100}),
      style(k, v) {
        styles[k] = v;
        return this;
      },
    };
    let prevWindow = global.window;
    global.window = /** @type {any} */ ({
      innerWidth: 1000,
      innerHeight: 600,
      scrollX: 0,
      scrollY: 0,
    });
    try {
      commonModule.positionTooltip(tooltip, 100, 100);
      assert.strictEqual(styles.left, '112px');
      assert.strictEqual(styles.top, '112px');

      // Near bottom-right: should flip above and left of cursor.
      commonModule.positionTooltip(tooltip, 900, 560);
      assert.strictEqual(styles.left, '688px');
      assert.strictEqual(styles.top, '448px');
    } finally {
      global.window = prevWindow;
    }
  });
});
