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

  it('Formats category percentages in legend HTML', () => {
    let plainHtml = colorModule.getColorLegendHtml({});
    assert.ok(plainHtml.includes('></span>User code</span>'));

    let withPctHtml = colorModule.getColorLegendHtml({
      user: 31.6,
      third_party: 0.2,
      stdlib: 0,
      builtin: 68.2,
    });
    assert.ok(withPctHtml.includes('User code 32%'));
    assert.ok(withPctHtml.includes('Third-party <1%'));
    assert.ok(withPctHtml.includes('Stdlib 0%'));
    assert.ok(withPctHtml.includes('Builtins 68%'));
  });
});
