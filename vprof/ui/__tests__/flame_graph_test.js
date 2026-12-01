'use strict';

const assert = require('node:assert/strict');
const {describe, it} = require('node:test');
const flameGraphModule = require('../flame_graph.js');

describe('CPU flame graph test suite', () => {
  it('Check getNodeName', () => {
    let node = {'stack': ['foo', '/path/to/bar.py', 10]};
    assert.strictEqual(
      flameGraphModule.FlameGraph.getNodeName_(node), 'foo (bar.py:10)');
  });

  it('Check getTruncatedNodeName', () => {
    let node = {'stack': ['parse_log_line', '/abs/path/log_pipeline.py', 10]};

    assert.strictEqual(
      flameGraphModule.FlameGraph.getTruncatedNodeName_(node, 30), '');
    assert.strictEqual(
      flameGraphModule.FlameGraph.getTruncatedNodeName_(node, 70),
      'parse_l\u2026');
    assert.strictEqual(
      flameGraphModule.FlameGraph.getTruncatedNodeName_(node, 120),
      'parse_log_line');
    assert.strictEqual(
      flameGraphModule.FlameGraph.getTruncatedNodeName_(node, 250),
      'parse_log_line (log_pipeline.py)');
    assert.strictEqual(
      flameGraphModule.FlameGraph.getTruncatedNodeName_(node, 400),
      'parse_log_line (log_pipeline.py:10)');
  });

  it('Check getLeafWithMaxY0', () => {
    let node1 = {'y0': 1};
    let node2 = {'y0': 2};
    let nested = {'y0': 3};
    let branch = {'y0': 1, 'children': [nested]};
    let nodes = {'children': [node1, node2, branch]};
    assert.strictEqual(
      flameGraphModule.FlameGraph.getLeafWithMaxY0_(nodes), nested);
  });
});
