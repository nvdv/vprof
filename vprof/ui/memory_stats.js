/**
 * @file Memory profiler UI module.
 */

'use strict';
const common = require('./common');
const d3 = require('d3');

/**
 * Represents memory chart.
 * @constructor
 * @param {any} parent - Parent element for memory chart.
 * @param {MemoryStats} data - Data for memory chart rendering.
 */
class MemoryChart {
  constructor(parent, data) {
    this.MARGIN_LEFT = 38;
    this.MARGIN_RIGHT = 12;
    this.MARGIN_TOP = 12;
    this.MARGIN_BOTTOM = 28;
    this.HEIGHT_PAD = 12;
    this.WIDTH_PAD = 12;
    this.Y_PADDING_RATIO = 0.08;
    this.MOUSE_X_OFFSET = 10;
    this.TICKS_NUMBER = 10;
    this.FOCUS_RADIUS = 5;
    this.DOT_RADIUS = 3;
    this.TOOLTIP_OFFSET = 35;
    this.HELP_MESSAGE = (
      '<p>&#8226; Scroll on graph to zoom</p>' +
      '<p>&#8226; Drag to pan when zoomed in</p>' +
      '<p>&#8226; Double click to reset zoom</p>');

    this.data_ = data;
    this.parent_ = parent;

    // Memory view div size should be specified in CSS to render SVG correctly.
    this.memoryView_ = this.parent_.append('div')
      .attr('class', 'memory-info-container');
    this.objectsTable_ = this.memoryView_.append('div')
      .attr('class', 'memory-table-wrapper')
      .append('div')
      .attr('class', 'memory-objects-table');
    this.memoryUsageGraph_ = this.memoryView_.append('div')
      .attr('class', 'memory-usage-graph');

    this.TABLE_WIDTH = this.objectsTable_.node().scrollWidth;
    this.HEIGHT = this.memoryUsageGraph_.node().scrollHeight - this.HEIGHT_PAD;
    this.WIDTH = this.memoryUsageGraph_.node().scrollWidth - this.WIDTH_PAD;
    this.GRAPH_HEIGHT = this.HEIGHT - (this.MARGIN_TOP + this.MARGIN_BOTTOM);
    this.GRAPH_WIDTH = this.WIDTH - (this.MARGIN_LEFT + this.MARGIN_RIGHT);
    this.AXIS_TEXT_X = this.GRAPH_WIDTH;
    this.AXIS_TEXT_Y = 12;
    this.AXIS_TEXT_Y_OFFSET = 30;
    this.ZOOM_SCALE_EXTENT = [1, 100];
    this.ZOOM_EXTENT = [[0, 0], [this.GRAPH_WIDTH, this.GRAPH_HEIGHT]];
    this.ZOOM_TRANSLATE_EXTENT = [
      [0, 0], [this.GRAPH_WIDTH, this.GRAPH_HEIGHT]];

    this.xScale_ = d3.scaleLinear()
      .domain(d3.extent(this.data_.codeEvents, (d) => d[0]))
      .range([0, this.GRAPH_WIDTH]);
    this.xAxis_ = d3.axisBottom()
      .scale(this.xScale_)
      .ticks(this.TICKS_NUMBER)
      .tickFormat(d3.format(',.0f'));

    // Set tick values explicitly when number of events is small.
    if (this.data_.codeEvents.length < this.TICKS_NUMBER) {
      let tickValues = [];
      for (let i = 0; i < this.data_.codeEvents.length; i++) {
        tickValues.push(i);
      }
      this.xAxis_.tickValues(tickValues);
    } else {
      this.xAxis_.ticks(this.TICKS_NUMBER);
    }

    this.yRange_ = d3.extent(this.data_.codeEvents, (d) => d[2]);
    this.renderLegend_();
    let yMin = this.yRange_[0] || 0;
    let yMax = this.yRange_[1] || 0;
    let ySpan = yMax - yMin;
    let yPad = ySpan > 0 ?
      ySpan * this.Y_PADDING_RATIO : Math.max(yMax * 0.1, 1);
    let yBottom = Math.max(0, yMin - yPad);
    let legendHeight = (this.legend_ && this.legend_.node &&
      this.legend_.node().offsetHeight) || 96;
    let topReserve = Math.min(legendHeight + 16, this.GRAPH_HEIGHT * 0.35);
    let usableHeight = Math.max(1, this.GRAPH_HEIGHT - topReserve);
    let topPad = Math.max(
      yPad, (yMax - yBottom) * (topReserve / usableHeight));
    this.yScale_ = d3.scaleLinear()
      .domain([yBottom, yMax + topPad])
      .range([this.GRAPH_HEIGHT, 0])
      .nice();
    this.yAxis_ = d3.axisLeft()
      .scale(this.yScale_);

    this.memoryArea_ = d3.area()
      .x((d) => this.xScale_(d[0]))
      .y0(this.GRAPH_HEIGHT)
      .y1((d) => this.yScale_(d[2]));
    this.memoryLine_ = d3.line()
      .x((d) => this.xScale_(d[0]))
      .y((d) => this.yScale_(d[2]));
  }

  /** Renders memory chart. */
  render() {
    let svg = this.memoryUsageGraph_.append('svg')
      .attr('width', this.WIDTH)
      .attr('height', this.HEIGHT);
    svg.append('defs')
      .append('clipPath')
      .attr('id', 'memory-graph-clip')
      .append('rect')
      .attr('width', this.GRAPH_WIDTH)
      .attr('height', this.GRAPH_HEIGHT);
    let canvas = svg.append('g')
      .attr('transform',
        'translate(' + this.MARGIN_LEFT + ',' + this.MARGIN_TOP + ')');

    let tooltip = this.memoryUsageGraph_.append('div')
      .attr('class', 'content-tooltip content-tooltip-invisible');

    this.renderObjectsTable_();
    this.renderHelp_();

    canvas.append('rect')
      .attr('class', 'memory-graph-overlay')
      .attr('width', this.GRAPH_WIDTH)
      .attr('height', this.GRAPH_HEIGHT)
      .style('fill', 'none')
      .style('pointer-events', 'all');

    let graphGroup = canvas.append('g')
      .attr('clip-path', 'url(#memory-graph-clip)');
    let areaPath = graphGroup.append('path')
      .attr('class', 'memory-graph');
    let linePath = graphGroup.append('path')
      .attr('class', 'memory-graph-line');

    let redrawPaths = (xScale) => {
      let domain = xScale.domain();
      let d0 = domain[0] || 0;
      let d1 = domain[1] || 0;
      let pts = MemoryChart.downsampleEvents_(
        this.data_.codeEvents, Math.floor(d0) - 2, Math.ceil(d1),
        Math.max(200, Math.floor(this.GRAPH_WIDTH)));
      areaPath.attr('d', this.memoryArea_.x((d) => xScale(d[0]))(pts));
      linePath.attr('d', this.memoryLine_.x((d) => xScale(d[0]))(pts));
    };
    redrawPaths(this.xScale_);

    let focus = canvas.append('circle')
      .style('display', 'none')
      .attr('class', 'memory-graph-focus')
      .attr('r', this.FOCUS_RADIUS)
      .attr('transform', 'translate(' + (-100) + ', '  + (-100) + ')');
    let focusXLine = canvas.append('line')
      .attr('class', 'memory-graph-focus-line')
      .attr('y1', this.GRAPH_HEIGHT);
    let focusYLine = canvas.append('line')
      .attr('class', 'memory-graph-focus-line')
      .attr('x1', 0);

    let xGroup = canvas.append('g')
      .attr('class', 'x memory-graph-axis')
      .attr('transform', 'translate(0,' + this.GRAPH_HEIGHT + ')')
      .call(this.xAxis_);
    xGroup.append('text')
      .attr('x', this.AXIS_TEXT_X)
      .attr('y', this.AXIS_TEXT_Y - this.AXIS_TEXT_Y_OFFSET)
      .attr('dy', '.71em')
      .text('Executed lines');

    let yGroup = canvas.append('g')
      .attr('class', 'y memory-graph-axis')
      .call(this.yAxis_);
    yGroup.append('text')
      .attr('transform', 'rotate(-90)')
      .attr('y', this.AXIS_TEXT_Y)
      .attr('dy', '.71em')
      .text('Memory usage, MB');

    let zoom = d3.zoom()
      .scaleExtent(this.ZOOM_SCALE_EXTENT)
      .extent(this.ZOOM_EXTENT)
      .translateExtent(this.ZOOM_TRANSLATE_EXTENT)
      .on('zoom', (event) => {
        let t = event.transform;
        let zx = t.rescaleX(this.xScale_);
        xGroup.call(this.xAxis_.scale(zx));
        redrawPaths(zx);
      });

    canvas.call(zoom)
      .on('dblclick.zoom', null)
      .on('dblclick', () => {
        if (typeof canvas.transition === 'function') {
          canvas.transition().duration(200).call(
            zoom.transform, d3.zoomIdentity);
        } else {
          canvas.call(zoom.transform, d3.zoomIdentity);
        }
      });
    canvas.style('pointer-events', 'all')
      .on('mouseover', () => this.showFocus_(focus, focusXLine, focusYLine))
      .on('mouseout', () => this.hideFocus_(
        focus, tooltip, focusXLine, focusYLine))
      .on('mousemove', (event) => this.redrawFocus_(
        event, canvas, focus, tooltip, focusXLine, focusYLine));
  }

  /** Renders memory chart legend. */
  renderLegend_() {
    let launchTime = common.formatTimestamp(this.data_.timestamp);
    let events = this.data_.codeEvents;
    let peakRss = this.yRange_[1] || 0;
    let delta = events.length ?
      events[events.length - 1][2] - events[0][2] : 0;
    let deltaStr = (delta >= 0 ? '+' : '') + delta.toFixed(2) + ' MB';
    this.legend_ = this.parent_.append('div')
      .attr('class', 'content-legend')
      .html('<p><b>Object name:</b> ' + this.data_.objectName + '</p>' +
            '<p><b>Peak RSS:</b> ' + peakRss.toFixed(2) + ' MB</p>' +
            '<p><b>Memory delta:</b> ' + deltaStr + '</p>' +
            '<p><b>Total lines executed:</b> ' +
            d3.format(',')(this.data_.totalEvents) +
            '</p>' + '<p><b>Timestamp:</b> ' + launchTime + '</p>')
      .style('right', '12px')
      .style('top', '38px');
  }

  /**
   * Hides graph focus, guiding lines and tooltip.
   * @param {Object} focus - Focus circle.
   * @param {Object} tooltip - Graph tooltip.
   * @param {Object} focusXLine - Guiding line parallel to OY.
   * @param {Object} focusYLine - Guiding line parallel to OX.
   */
  hideFocus_(focus, tooltip, focusXLine, focusYLine) {
    focus.style('display', 'none');
    tooltip.attr('class', 'content-tooltip content-tooltip-invisible');
    focusXLine.style('display', 'none');
    focusYLine.style('display', 'none');
  }

  /**
   * Shows graph focus and guiding lines.
   * @param {Object} focus - Focus circle.
   * @param {Object} focusXLine - Guiding line parallel to OY.
   * @param {Object} focusYLine - Guiding line parallel to OX.
   */
  showFocus_(focus, focusXLine, focusYLine) {
    focus.style('display', null);
    focusXLine.style('display', null);
    focusYLine.style('display', null);
  }

  /**
   * Redraws graph focus, guiding lines and tooltip.
   * @param {Object} event - Mouse event.
   * @param {Object} canvas - Graph canvas.
   * @param {Object} focus - Focus circle.
   * @param {Object} tooltip - Graph tooltip.
   * @param {Object} focusXLine - Guiding line parallel to OY.
   * @param {Object} focusYLine - Guiding line parallel to OX.
   */
  redrawFocus_(event, canvas, focus, tooltip,
    focusXLine, focusYLine) {
    if (!this.data_.codeEvents.length) {
      return;
    }
    let t = d3.zoomTransform(canvas.node());
    let crds = d3.pointer(event, canvas.node());
    let xCoord = (crds[0] - t.x) / t.k;
    let maxIndex = this.data_.codeEvents.length - 1;
    let closestIndex = Math.min(
      Math.max(Math.round(this.xScale_.invert(xCoord)) - 1, 0), maxIndex);
    let closestY = this.yScale_(this.data_.codeEvents[closestIndex][2]);
    let closestX = t.k * this.xScale_(
      this.data_.codeEvents[closestIndex][0]) + t.x;

    focus.attr('transform', 'translate(' + closestX + ', ' +
              closestY + ')');
    focusXLine.attr('x1', closestX)
      .attr('x2', closestX)
      .attr('y2', closestY);
    focusYLine.attr('y1', closestY)
      .attr('x2', closestX)
      .attr('y2', closestY);
    let tooltipText = MemoryChart.generateTooltipText_(
      this.data_.codeEvents[closestIndex]);
    tooltip.attr('class', 'content-tooltip content-tooltip-visible')
      .html(tooltipText);
    common.positionTooltip(
      tooltip, this.TABLE_WIDTH + closestX,
      Math.max(36, closestY + this.MARGIN_TOP));
    this.avoidLegendOverlap_(tooltip);
  }

  /**
   * Nudges the tooltip out of the way if it overlaps the metadata legend.
   * @param {Object} tooltip - Graph tooltip selection.
   */
  avoidLegendOverlap_(tooltip) {
    let tipNode = tooltip.node ? tooltip.node() : null;
    let legendNode = this.legend_ && this.legend_.node ?
      this.legend_.node() : null;
    if (!tipNode || !legendNode || !tipNode.getBoundingClientRect ||
        !legendNode.getBoundingClientRect) {
      return;
    }
    let tipRect = tipNode.getBoundingClientRect();
    let legRect = legendNode.getBoundingClientRect();
    let overlaps = (
      tipRect.left < legRect.right && tipRect.right > legRect.left &&
      tipRect.top < legRect.bottom && tipRect.bottom > legRect.top);
    if (!overlaps) {
      return;
    }
    let scrollX = typeof window !== 'undefined' ? (window.scrollX || 0) : 0;
    let scrollY = typeof window !== 'undefined' ? (window.scrollY || 0) : 0;
    let leftOfLegend = legRect.left + scrollX - tipRect.width - 10;
    if (leftOfLegend >= 8) {
      tooltip.style('left', leftOfLegend + 'px');
    } else {
      tooltip.style('top', (legRect.bottom + scrollY + 8) + 'px');
    }
  }

  /**
   * Generates tooltip text from line stats.
   * @static
   * @param {MemoryEvent | null} stats - Memory stats of line of code.
   * @returns {string}
   */
  static generateTooltipText_(stats) {
    let result = '';
    if (stats) {
      let functionName = common.escapeHtml(common.formatFuncName(stats[3]));
      result = ('<p><b>Executed line:</b> ' + d3.format(',')(stats[0]) +
                '</p>' +
                '<p><b>Line number:</b> ' + stats[1] + '</p>' +
                '<p><b>Function name:</b> ' + functionName + '</p>' +
                '<p><b>Filename:</b> ' + stats[4] + '</p>' +
                '<p><b>Memory usage:</b> ' + stats[2] + ' MB</p>');
    }
    return result;
  }

  /** Renders memory chart help. */
  renderHelp_() {
    this.parent_.append('div')
      .attr('class', 'tabhelp inactive-tabhelp')
      .html(this.HELP_MESSAGE);
  }


  /** Renders object count table. */
  renderObjectsTable_() {
    let tableName = this.objectsTable_.append('tr')
      .attr('class', 'memory-table-name');

    tableName.append('td')
      .text('Objects in memory');
    tableName.append('td')
      .text('');

    let tableHeader = this.objectsTable_.append('tr')
      .attr('class', 'memory-table-header');

    tableHeader.append('td')
      .text('Objects');
    tableHeader.append('td')
      .text('Count');

    let countRows = this.objectsTable_.selectAll('.memory-table-row')
      .data(this.data_.objectsCount)
      .enter()
      .append('tr')
      .attr('class', 'memory-table-row');

    countRows.append('td')
      .attr('title', (d) => d[0])
      .text((d) => d[0]);
    countRows.append('td')
      .text((d) => d3.format(',')(d[1]));
  }

  /**
   * Min/max bucket downsampling over [startIdx, endIdx] for fast SVG rendering.
   * Preserves every local peak and valley; returns exact slice when zoomed in.
   * @static
   * @param {MemoryEvent[]} events - Full codeEvents array.
   * @param {number} startIdx - Inclusive start index.
   * @param {number} endIdx - Inclusive end index.
   * @param {number} maxBuckets - Number of horizontal buckets (~GRAPH_WIDTH).
   * @returns {MemoryEvent[]}
   */
  static downsampleEvents_(events, startIdx, endIdx, maxBuckets) {
    if (!events.length) {
      return [];
    }
    let lo = Math.max(0, startIdx);
    let hi = Math.min(events.length - 1, endIdx);
    let count = hi - lo + 1;
    if (count <= 0) {
      return [];
    }
    if (count <= maxBuckets * 2) {
      return events.slice(lo, hi + 1);
    }
    let sampled = [];
    let step = count / maxBuckets;
    for (let b = 0; b < maxBuckets; b++) {
      let bStart = lo + Math.floor(b * step);
      let bEnd = Math.min(hi, lo + Math.floor((b + 1) * step) - 1);
      let minIdx = bStart;
      let maxIdx = bStart;
      for (let i = bStart + 1; i <= bEnd; i++) {
        if (events[i][2] < events[minIdx][2]) {
          minIdx = i;
        }
        if (events[i][2] > events[maxIdx][2]) {
          maxIdx = i;
        }
      }
      if (minIdx <= maxIdx) {
        sampled.push(events[minIdx]);
        if (maxIdx !== minIdx) {
          sampled.push(events[maxIdx]);
        }
      } else {
        sampled.push(events[maxIdx], events[minIdx]);
      }
    }
    return sampled;
  }
}

/**
 * Renders memory chart and attaches it to the parent.
 * @param {MemoryStats} data - Data for memory chart rendering.
 * @param {any} parent - Memory chart parent element.
 */
function renderMemoryStats(data, parent) {
  let memoryChart = new MemoryChart(parent, data);
  memoryChart.render();
}

module.exports = {
  'MemoryChart': MemoryChart,
  'renderMemoryStats': renderMemoryStats,
};
