'use strict';

const assert = require('node:assert/strict');
const {describe, it} = require('node:test');
const colorModule = require('../color.js');

describe('Color module test suite', () => {
  it('Maps code-origin categories to fill and text colors', () => {
    assert.strictEqual(colorModule.getColor('user'), '#e0ad42');
    assert.strictEqual(colorModule.getColor('stdlib'), '#6eb6a6');
    assert.strictEqual(
      colorModule.getColor('unknown'), colorModule.CODE_CATEGORIES[0].color);
    assert.strictEqual(colorModule.getTextColor('user'), '#2c3539');
    assert.strictEqual(colorModule.getTextColor('builtin'), '#fffdf6');
  });
});
