/**
 * @file Flame graph UI module.
 */

'use strict';
const color = require('./color');
const common = require('./common');
const d3 = require('d3');

/**
 * Represents flame graph.
 * @constructor
 * @param {any} parent - Parent element for flame graph.
 * @param {FlameGraphStats} data - Data for flame graph rendering.
 */
class FlameGraph {
  constructor(parent, data) {
    this.PAD_SIZE = 16;
    this.HEIGHT = parent.node().scrollHeight - this.PAD_SIZE;
    this.WIDTH = parent.node().scrollWidth - this.PAD_SIZE;
    this.TEXT_OFFSET_X = 5;
    this.TEXT_OFFSET_Y= 14;
    this.TEXT_CUTOFF = 0.075 * this.WIDTH;
    this.MIN_TEXT_HEIGHT = 18;
    this.ZOOM_DURATION_MS = 250;
    this.HELP_MESSAGE = (
      '<p>&#8226; Hover over node to see node call stats</p>' +
      '<p>&#8226; Click on node to zoom</p>' +
      '<p>&#8226; Double click or click blank space to restore ' +
      'original scale</p>');
    this.NO_DATA_MESSAGE = (
      'Sorry, no samples. Seems like run time is less than sampling interval.');
    this.data_ = data;
    this.parent_ = parent;
    this.isZoomed_ = false;
    this.xScale_ = d3.scaleLinear().domain([0, 1]).range([0, this.WIDTH]);
    this.yScale_ = d3.scaleLinear().domain([0, 1]).range([0, this.HEIGHT]);
    this.flameGraph_ = d3.partition();
  }

  /** Renders flame graph. */
  render() {
    let canvas = this.parent_.append('svg')
      .attr('width', this.WIDTH)
      .attr('height', this.HEIGHT)
      .attr('transform', 'rotate(180)');

    let tooltip = this.parent_.append('div')
      .attr('class', 'content-tooltip content-tooltip-invisible');

    this.renderLegend_();
    this.renderHelp_();

    // Display message and stop if callStats is empty.
    if (Object.keys(this.data_.callStats).length === 0) {
      this.renderNoDataMessage_();
      return;
    }

    let nodes = d3.hierarchy(this.data_.callStats)
      .each((d) => d.value = d.data.sampleCount);

    this.flameGraph_(nodes);

    let cells = canvas.selectAll('.flame-graph-cell')
      .data(nodes.descendants())
      .enter()
      .append('g')
      .attr('class', 'flame-graph-cell');

    // Render flame graph nodes.
    nodes = cells.append('rect')
      .attr('class', 'flame-graph-rect-normal')
      .attr('x', (d) => this.xScale_(d.x0))
      .attr('y', (d) => this.yScale_(d.y0))
      .attr('width', (d) => this.xScale_(d.x1 - d.x0))
      .attr('height', (d) => this.yScale_(d.y1 - d.y0))
      .style('fill', (d) => color.getColor(d.data.category))
      .on('mouseover', (event, d) =>
        this.showTooltip_(event.currentTarget, tooltip, d.data, event))
      .on('mouseout', (event) =>
        this.hideTooltip_(event.currentTarget, tooltip));

    let titles = cells.append('text')
      .attr('x', (d) => this.xScale_(d.x0) + this.TEXT_OFFSET_X)
      .attr('y', (d) => this.yScale_(d.y0) + this.TEXT_OFFSET_Y)
      .attr('transform', (d) => {
        // Reverse text back.
        let rx = this.xScale_(d.x0) + (
          this.xScale_(d.x1) - this.xScale_(d.x0)) / 2;
        let ry = this.yScale_(d.y0) + (
          this.yScale_(d.y1) - this.yScale_(d.y0)) / 2;
        return 'rotate(180, ' + rx + ', ' + ry + ')';
      })
      .text((d, i, n) => {
        let nodeWidth = n[i].previousElementSibling.getAttribute('width');
        return FlameGraph.getTruncatedNodeName_(d.data, nodeWidth); })
      .style('fill', (d) => color.getTextColor(d.data.category))
      .attr('visibility', (d, i, n) => {
        let nodeHeight = n[i].previousElementSibling.getAttribute('height');
        return nodeHeight > this.MIN_TEXT_HEIGHT ? 'visible': 'hidden';
      });

    nodes.on('click', (event, d) => {
      if (event && event.stopPropagation) {
        event.stopPropagation();
      }
      this.zoomIn_(d, nodes, titles);
    });
    this.parent_.on('click', (event) => {
      if (this.isZoomed_ && event &&
          (event.target === canvas.node() ||
           event.target === this.parent_.node())) {
        this.zoomOut_(nodes, titles);
      }
    });
    canvas.on('dblclick', () => this.zoomOut_(nodes, titles));
  }

  /**
   * Handles zoom in.
   * @param {Object} node - Focus node.
   * @param {Object} allNodes - All flame graph nodes.
   * @param {Object} titles - All flame graph node titles.
   */
  zoomIn_(node, allNodes, titles) {
    let leaf = FlameGraph.getLeafWithMaxY0_(node);
    this.xScale_.domain([node.x0, node.x1]);
    this.yScale_.domain([node.y0, leaf.y0 + (leaf.y1 - leaf.y0)]);
    this.isZoomed_ = true;
    this.redraw_(allNodes, titles);
  }

  /**
   * Returns leaf node that has max y0 value.
   * Used to determine zoom region.
   * @param {Object} node - Focus node.
   * @returns {Object}
   */
  static getLeafWithMaxY0_(node) {
    let leaves = [];
    let getLeaves = (node) => {
      if (!node.hasOwnProperty('children')) {
        leaves.push(node);
      } else {
        for (let i = 0; i < node.children.length; i++) {
          getLeaves(node.children[i]);
        }
      }
    };
    getLeaves(node);

    let leafWithMaxY0 = leaves[0];
    for (let i = 0; i < leaves.length; i++) {
      if (leaves[i].y0 > leafWithMaxY0.y0) {
        leafWithMaxY0 = leaves[i];
      }
    }
    return leafWithMaxY0;
  }

  /**
   * Handles zoom out.
   * @param {Object} allNodes - All flame graph nodes.
   * @param {Object} titles - All flame graph node titles.
   */
  zoomOut_(allNodes, titles) {
    this.xScale_.domain([0, 1]);
    this.yScale_.domain([0, 1]);
    this.isZoomed_ = false;
    this.redraw_(allNodes, titles);
  }

  /**
   * Redraws flame graph bars and titles with a smooth transition.
   * @param {Object} allNodes - All flame graph nodes.
   * @param {Object} titles - All flame graph node titles.
   */
  redraw_(allNodes, titles) {
    let reducedMotion = (
      typeof window !== 'undefined' &&
      typeof window.matchMedia === 'function' &&
      window.matchMedia('(prefers-reduced-motion: reduce)').matches);
    let duration = reducedMotion ? 0 : this.ZOOM_DURATION_MS;
    let useTransition = (
      duration > 0 && typeof allNodes.transition === 'function');

    let nodesTarget = allNodes;
    let titlesTarget = titles;
    if (useTransition) {
      let t = d3.transition().duration(duration).ease(d3.easeCubicOut);
      nodesTarget = allNodes.transition(t);
      titlesTarget = titles.transition(t);
    }

    nodesTarget
      .attr('x', (d) => this.xScale_(d.x0))
      .attr('y', (d) => this.yScale_(d.y0))
      .attr('width', (d) => this.xScale_(d.x1) - this.xScale_(d.x0))
      .attr('height', (d) => this.yScale_(d.y1) - this.yScale_(d.y0));

    this.redrawTitles_(titles, titlesTarget);
  }

  /**
   * Redraws node titles based on current xScale and yScale states.
   * @param {Object} titles - All flame graph node titles.
   * @param {Object} [titlesTarget] - Selection or transition for geometry.
   */
  redrawTitles_(titles, titlesTarget = titles) {
    titles
      .text((d) => {
        let nodeWidth = this.xScale_(d.x1) - this.xScale_(d.x0);
        return FlameGraph.getTruncatedNodeName_(d.data, nodeWidth);
      })
      .attr('visibility', (d) => {
        let nodeHeight = this.yScale_(d.y1) - this.yScale_(d.y0);
        return (nodeHeight > this.MIN_TEXT_HEIGHT) ? 'visible' : 'hidden';
      });
    titlesTarget
      .attr('x', (d) => this.xScale_(d.x0) + this.TEXT_OFFSET_X)
      .attr('y', (d) => this.yScale_(d.y0) + this.TEXT_OFFSET_Y)
      .attr('transform', (d) => {
        // Reverse text back.
        let rx = this.xScale_(d.x0) + (
          this.xScale_(d.x1) - this.xScale_(d.x0)) / 2;
        let ry = this.yScale_(d.y0) + (
          this.yScale_(d.y1) - this.yScale_(d.y0)) / 2;
        return 'rotate(180, ' + rx + ', ' + ry + ')';
      });
  }

  /**
   * Shows tooltip and highlights flame graph node.
   * @param {Object} element - Flame graph node.
   * @param {Object} tooltip - Tooltip element.
   * @param {Object} node - Function call info.
   * @param {Object} event - Mouse event.
   */
  showTooltip_(element, tooltip, node, event) {
    d3.select(element).attr('class', 'flame-graph-rect-highlight');
    let funcName = common.escapeHtml(common.formatFuncName(node.stack[0]));
    let filename = node.stack[1].replace(/</g, "&lt;").replace(/>/g, "&gt;");
    let percentage = Math.round(Number(node.samplePercentage) * 100) / 100;
    tooltip.attr('class', 'content-tooltip content-tooltip-visible')
      .html('<p><b>Function name:</b> ' + funcName + '</p>' +
            '<p><b>Line number:</b> ' + node.stack[2] +'</p>' +
            '<p><b>Filename:</b> ' + filename +'</p>' +
            '<p><b>Sample count:</b> ' + node.sampleCount + '</p>' +
            '<p><b>Percentage:</b> ' + percentage +'%</p>');
    common.positionTooltip(tooltip, event.pageX, event.pageY);
  }

  /**
   * Hides tooltip.
   * @param {Object} element - Highlighted flame graph node.
   * @param {Object} tooltip - Tooltip element.
   */
  hideTooltip_(element, tooltip) {
    d3.select(element).attr('class', 'flame-graph-rect-normal');
    tooltip.attr('class', 'content-tooltip content-tooltip-invisible');
  }

  /** Renders flame graph legend. */
  renderLegend_() {
    let launchTime = common.formatTimestamp(this.data_.timestamp);
    this.parent_.append('div')
      .attr('class', 'content-legend')
      .html('<p><b>Object name:</b> ' + this.data_.objectName + '</p>' +
            '<p><b>Run time:</b> ' +
            Number(this.data_.runTime).toFixed(4) + ' s</p>' +
            '<p><b>Total samples:</b> ' + this.data_.totalSamples + '</p>' +
            '<p><b>Sample interval:</b> ' + this.data_.sampleInterval +
            ' s</p>' +
            '<p><b>Timestamp:</b> ' + launchTime + '</p>' +
            color.getColorLegendHtml())
      .style('right', '12px')
      .style('top', '38px');
  }

  /** Renders flame graph help. */
  renderHelp_() {
    this.parent_.append('div')
      .attr('class', 'tabhelp inactive-tabhelp')
      .html(this.HELP_MESSAGE);
  }

  /** Renders message when callStats is empty. */
  renderNoDataMessage_() {
    this.parent_.append('div')
      .attr('class', 'flame-graph-no-data-message')
      .html(this.NO_DATA_MESSAGE);
  }

  /**
   * Returns compact function info using filename basename.
   * @static
   * @param {Object} d - Object representing function call info.
   * @returns {string}
   */
  static getNodeName_(d) {
    let funcName = common.formatFuncName(d.stack[0]);
    let base = d.stack[1].split(/[\\/]/).pop() || d.stack[1];
    return funcName + ' (' + base + ':' + d.stack[2] + ')';
  }

  /**
   * Truncates function name depending on flame graph node length.
   * @static
   * @param {Object} d - Function info.
   * @param {number} rectLength - Length of flame graph node.
   * @returns {string}
   */
  static getTruncatedNodeName_(d, rectLength) {
    let maxChars = Math.floor((rectLength - 10) / 7);
    if (maxChars < 5) {
      return '';
    }
    let full = FlameGraph.getNodeName_(d);
    if (full.length <= maxChars) {
      return full;
    }
    let funcName = common.formatFuncName(d.stack[0]);
    let base = d.stack[1].split(/[\\/]/).pop() || d.stack[1];
    let withFile = funcName + ' (' + base + ')';
    if (withFile.length <= maxChars) {
      return withFile;
    }
    if (funcName.length <= maxChars) {
      return funcName;
    }
    return funcName.slice(0, maxChars - 1) + '\u2026';
  }
}

/**
 * Renders flame graph and attaches it to the parent.
 * @param {FlameGraphStats} data - Data for flame graph rendering.
 * @param {any} parent - Flame graph parent element.
 */
function renderFlameGraph(data, parent) {
  let flameGraph = new FlameGraph(parent, data);
  flameGraph.render();
}

module.exports = {
  'FlameGraph': FlameGraph,
  'renderFlameGraph': renderFlameGraph,
};
