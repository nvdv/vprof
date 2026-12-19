/**
 * @file Profiler wrapper UI module.
 */

'use strict';
const color = require('./color');
const common = require('./common');
const d3 = require('d3');

/**
 * Represents Python profiler UI.
 * @constructor
 * @param {any} parent - Parent element for profiler output.
 * @param {ProfilerStats} data - Data for output rendering.
 */
class Profiler {
  constructor(parent, data) {
    this.HELP_MESSAGE = (
      '<p>&#8226; Hover over record to see detailed stats</p>');

    this.data_ = data;
    this.parent_ = parent;
  }

  /** Renders profiler output */
  render() {
    let content = this.parent_.append('div')
      .attr('class', 'profiler-content');

    let tooltip = this.parent_.append('div')
      .attr('class', 'content-tooltip content-tooltip-invisible');

    let recordsTable = content.append('div')
      .attr('class', 'profiler-record-table-wrapper')
      .append('div')
      .attr('class', 'profiler-record-table');

    recordsTable.append('tr')
      .attr('class', 'profiler-record-table-header')
      .html(
        '<td>Color</td>' +
        '<td>%</td>' +
        '<td>Function name</td>' +
        '<td>Filename</td>' +
        '<td>Line</td>' +
        '<td>Time</td>');

    this.renderLegend_(content, recordsTable);
    this.renderHelp_();

    let records = recordsTable.selectAll('.profiler-record-normal')
      .data(this.data_.callStats)
      .enter()
      .append('tr')
      .attr('class', 'profiler-record-normal')
      .classed(
        'profiler-record-non-user',
        (d) => (d[11] ? d[11] !== 'user' : Boolean(d[10])))
      .on('mouseover', (event, d) =>
        this.showTooltip_(event.currentTarget, tooltip, d, event))
      .on('mouseout', (event) =>
        this.hideTooltip_(event.currentTarget, tooltip));

    records.append('td')
      .attr('class', 'profiler-record-color')
      .style('background', (d) => color.getColor(d[11]));

    records.append('td')
      .attr('class', 'profiler-record-percentage')
      .html((d) => d[4] + '%');

    records.append('td')
      .attr('class', 'profiler-record-funcname')
      .html((d) => common.escapeHtml(d[2]));

    records.append('td')
      .attr('class', 'profiler-record-filename')
      .text((d) => common.shortenPath(d[0]));

    records.append('td')
      .attr('class', 'profiler-record-lineno')
      .html((d) => d[1]);

    records.append('td')
      .attr('class', 'profiler-record-cumtime')
      .html((d) => d[3] + 's');
  }

  /**
   * Shows record tooltip.
   * @param {Object} element - Profiler record element.
   * @param {Object} tooltip - Tooltip element.
   * @param {Object} node - Profiler record info
   * @param {Object} event - Mouse event.
   */
  showTooltip_(element, tooltip, node, event) {
    d3.select(element)
      .classed('profiler-record-normal', false)
      .classed('profiler-record-highlight', true);
    let funcName = common.escapeHtml(node[2]);
    let fileName = common.escapeHtml(node[0]);
    tooltip.attr('class', 'content-tooltip content-tooltip-visible')
      .html('<p><b>Function name:</b> ' + funcName + '</p>' +
            '<p><b>Line number:</b> ' + node[1] +'</p>' +
            '<p><b>Filename:</b> ' + fileName +'</p>' +
            '<p><b>Cumulative time:</b> ' + node[3] +'s</p>' +
            '<p><b>Number of calls:</b> ' + d3.format(',')(node[5]) + '</p>' +
            '<p><b>Cumulative calls:</b> ' + d3.format(',')(node[6]) + '</p>' +
            '<p><b>Time per call:</b> ' + Number(node[7]).toFixed(6) +'s</p>');
    common.positionTooltip(tooltip, event.pageX, event.pageY);
  }

  /**
   * Hides record tooltip.
   * @param {Object} element - Profiler record element.
   * @param {Object} tooltip - Tooltip element.
   */
  hideTooltip_(element, tooltip) {
    d3.select(element)
      .classed('profiler-record-highlight', false)
      .classed('profiler-record-normal', true);
    tooltip.attr('class', 'content-tooltip content-tooltip-invisible');
  }

  /** Renders profiler tab legend and stdlib filter toggle. */
  renderLegend_(parent, recordsTable) {
    let launchTime = common.formatTimestamp(this.data_.timestamp);
    let legendWrap = parent.append('div')
      .attr('class', 'profiler-legend');
    legendWrap.append('div')
      .attr('class', 'content-legend')
      .append('text')
      .html('<p><b>Object name:</b> ' + this.data_.objectName + '</p>' +
            '<p><b>Total time:</b> ' +
            Number(this.data_.totalTime).toFixed(4) + 's</p>' +
            '<p><b>Primitive calls:</b> ' +
            d3.format(',')(this.data_.primitiveCalls) + '</p>' +
            '<p><b>Total calls:</b> ' +
            d3.format(',')(this.data_.totalCalls) + '</p>' +
            '<p><b>Timestamp:</b> ' + launchTime + '</p>' +
            color.getColorLegendHtml(this.data_.categoryPercentages));

    let filterLabel = legendWrap.append('label')
      .attr('class', 'profiler-filter');
    filterLabel.append('input')
      .attr('type', 'checkbox')
      .on('change', (event) => {
        recordsTable.classed(
          'profiler-user-only', Boolean(event.currentTarget.checked));
      });
    filterLabel.append('span')
      .text(' User code only');
  }

  /** Renders profiler tab help. */
  renderHelp_() {
    this.parent_.append('div')
      .attr('class', 'tabhelp inactive-tabhelp')
      .html(this.HELP_MESSAGE);
  }
}

/**
 * Renders profiler output and attaches it to the parent.
 * @param {ProfilerStats} data - Data for profiler output.
 * @param {any} parent - Profiler output parent element.
 */
function renderProfilerOutput(data, parent) {
  let profilerOutput = new Profiler(parent, data);
  profilerOutput.render();
}

module.exports = {
  'Profiler': Profiler,
  'renderProfilerOutput': renderProfilerOutput,
};
