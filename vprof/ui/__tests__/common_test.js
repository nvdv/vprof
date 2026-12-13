'use strict';

const assert = require('node:assert/strict');
const {describe, it} = require('node:test');
const commonModule = require('../common.js');

describe('Common module test suite', () => {
  it('Check shortenPath', () => {
    assert.strictEqual(commonModule.shortenPath('~'), '~');
    assert.strictEqual(
      commonModule.shortenPath('<frozen abc>'), '<frozen abc>');
    assert.strictEqual(commonModule.shortenPath(''), '');

    assert.strictEqual(
      commonModule.shortenPath(
        '/tmp/uv/lib/python3.15/site-packages/jinja2/environment.py'),
      'jinja2/environment.py');
    assert.strictEqual(
      commonModule.shortenPath(
        'C:\\venv\\Lib\\site-packages\\flask\\app.py'),
      'flask\\app.py');

    assert.strictEqual(
      commonModule.shortenPath(
        '/usr/local/cpython-3.15.2-macos/lib/python3.15/collections/__init__.py'
      ),
      'collections/__init__.py');
    assert.strictEqual(
      commonModule.shortenPath('C:\\Python315\\Lib\\json\\decoder.py'),
      'json\\decoder.py');

    assert.strictEqual(
      commonModule.shortenPath('/Users/nv/code/vprof/examples/guestbook.py'),
      '\u2026/vprof/examples/guestbook.py');
    assert.strictEqual(
      commonModule.shortenPath('examples/log_pipeline.py'),
      'examples/log_pipeline.py');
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
