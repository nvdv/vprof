'use strict';

const assert = require('node:assert/strict');
const {describe, it} = require('node:test');
const codeHeatmapModule = require('../code_heatmap.js');
const {installFakeDom} = require('./dom_helper.js');

describe('Code heatmap test suite', () => {
  it('Check renderCode', () => {
    let origFormat = codeHeatmapModule.CodeHeatmap.prototype.formatSrcLine_;
    try {
      codeHeatmapModule.CodeHeatmap.prototype.formatSrcLine_ = (n) => String(n);
      let data = {objectName: 'test.py', runTime: 1.0, heatmaps: []};
      let calculator = new codeHeatmapModule.CodeHeatmap({}, data);

      let codeStats1 = {
        'srcCode': [
          ['line', 1, 'foo'], ['line', 2, 'bar'], ['line', 3, 'baz']],
        'heatmap': {1: 0.1, 2: 0.2, 3: 0.2},
        'executionCount': {1: 1, 2: 1, 3: 1},
      };

      let expectedResult1 = {
        'srcCode': '123',
        'timeMap': {0: 0.1, 1: 0.2, 2: 0.2},
        'countMap': {0: 1, 1: 1, 2: 1}
      };
      assert.deepStrictEqual(
        calculator.renderCode_(codeStats1), expectedResult1);

      let codeStats2 = {
        'srcCode': [
          ['line', 1, 'foo'], ['line', 2, 'bar'],
          ['skip', 5], ['line', 8, 'hahaha']],
        'heatmap': {1: 0.1, 2: 0.1, 8: 0.3},
        'executionCount': {1: 1, 2: 1, 8: 1},
      };

      let expectedResult2 = {
        'srcCode': "12<div class='heatmap-skip-line'>5 lines skipped</div>8",
        'timeMap': {0: 0.1, 1: 0.1, 2: 0.3},
        'countMap': {0: 1, 1: 1, 2: 1}
      };
      assert.deepStrictEqual(
        calculator.renderCode_(codeStats2), expectedResult2);
    } finally {
      codeHeatmapModule.CodeHeatmap.prototype.formatSrcLine_ = origFormat;
    }
  });

  it('Check formatSrcLine highlights Python and applies heat color', () => {
    let calculator = new codeHeatmapModule.CodeHeatmap(
      {}, {objectName: 'test.py', runTime: 1.0, heatmaps: []});
    let hotLine = calculator.formatSrcLine_(10, 'def foo():', 0.5, 0, 0);
    assert.ok(hotLine.includes('heatmap-src-line-normal'));
    assert.ok(hotLine.includes("id='heatmap-line-0-10'"));
    assert.ok(hotLine.includes('10'));
    assert.ok(hotLine.includes('hljs-keyword'));
    assert.ok(!hotLine.includes("background-color: '"));

    let coldLine = calculator.formatSrcLine_(11, 'pass', 0);
    assert.ok(coldLine.includes("background-color: '"));
  });

  it('Computes and renders top hotspots in descending runtime order', () => {
    let env = installFakeDom();
    try {
      const mod = require('../code_heatmap.js');
      /** @type {CodeHeatmapStats} */
      let data = {
        objectName: 'pkg',
        runTime: 2.0,
        heatmaps: [
          {
            name: '/abs/a.py',
            runTime: 1.5,
            srcCode: [
              ['line', 1, '    x = work()'],
              ['line', 2, '    y = fast()'],
            ],
            heatmap: {1: 1.25, 2: 0.002},
            executionCount: {1: 1, 2: 1},
          },
          {
            name: '/abs/b.py',
            runTime: 0.5,
            srcCode: [
              ['line', 7, '    return heavy()'],
              ['line', 8, '    pass'],
            ],
            heatmap: {7: 0.5, 8: 0},
            executionCount: {7: 3, 8: 1},
          },
        ],
      };

      let hotspots = mod.CodeHeatmap.getTopHotspots_(
        data.heatmaps, data.runTime, 2);
      assert.strictEqual(hotspots.length, 2);
      assert.strictEqual(hotspots[0].lineNumber, 1);
      assert.strictEqual(hotspots[0].time, '1.25s');
      assert.strictEqual(hotspots[0].pct, '63%');
      assert.strictEqual(hotspots[0].code, 'x = work()');
      assert.strictEqual(hotspots[1].lineNumber, 7);
      assert.strictEqual(hotspots[1].time, '500ms');

      let parent = env.d3.select('body')
        .append('div')
        .attr('id', 'code-heatmap-tab');
      mod.renderCodeHeatmap(data, parent);

      let links = env.body.queryAll('.heatmap-hotspot-link');
      assert.strictEqual(links.length, 3);
      assert.strictEqual(links[0].getAttribute('href'), '#heatmap-line-0-1');
      assert.strictEqual(links[1].getAttribute('href'), '#heatmap-line-1-7');
      let locs = env.body.queryAll('.heatmap-hotspot-loc');
      assert.strictEqual(locs[0].textContent, 'a.py:1');
      assert.strictEqual(locs[1].textContent, 'b.py:7');
    } finally {
      env.restore();
    }
  });

  it('Scales line colors against max single-line runtime', () => {
    let data = {
      objectName: 'test.py',
      runTime: 10.0,
      heatmaps: [{
        name: 'test.py',
        runTime: 10.0,
        srcCode: [],
        heatmap: {1: 0.1, 2: 2.0},
        executionCount: {1: 1, 2: 1},
      }],
    };
    let calculator = new codeHeatmapModule.CodeHeatmap({}, data);
    assert.deepStrictEqual(
      calculator.lineHeatmapScale_.domain(), [calculator.MIN_RUN_TIME, 2.0]);
    assert.deepStrictEqual(
      calculator.heatmapScale_.domain(), [calculator.MIN_RUN_TIME, 10.0]);
  });
});
