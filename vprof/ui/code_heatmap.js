/**
 * @file Code heatmap UI module.
 */

'use strict';
const common = require('./common');
const d3 = require('d3');
const hljs = require('highlight.js/lib/core');
const python = require('highlight.js/lib/languages/python');
hljs.registerLanguage('python', python);

const HOTSPOT_LIMIT = 15;

/**
 * Represents code heatmap.
 * @constructor
 * @param {any} parent - Parent element for code heatmap.
 * @param {CodeHeatmapStats} data - Data for code heatmap rendering.
 * @property {number} MIN_RUN_TIME - Min value for line execution time.
 * @property {number} MAX_RUN_TIME - Max value for line execution time.
 * @property {string} MIN_RUN_COLOR - Color that represents MIN_RUN_TIME.
 * @property {string} MAX_RUN_COLOR - Color that represents MAX_RUN_TIME.
 * @property {string} HELP_MESSAGE - Tooltip help message.
 */
class CodeHeatmap {
  constructor(parent, data) {
    this.MIN_RUN_TIME = 0.000001;
    this.MAX_RUN_TIME = data.runTime;
    this.MIN_RUN_COLOR = '#f5f2dc';
    this.MAX_RUN_COLOR = '#8da32a';
    this.HELP_MESSAGE = (
      '<p>&#8226; Hover over line to see execution time and ' +
      'line execution count.</p>' +
      '<p>&#8226; Click a hotspot on the left to jump to that line.</p>');

    this.data_ = data;
    this.parent_ = parent;
    this.heatmapScale_ = d3.scalePow()
      .exponent(0.45)
      .domain([this.MIN_RUN_TIME, this.MAX_RUN_TIME])
      .range([this.MIN_RUN_COLOR, this.MAX_RUN_COLOR]);

    let maxLineTime = 0;
    for (let i = 0; i < data.heatmaps.length; i++) {
      let times = Object.values(data.heatmaps[i].heatmap);
      for (let j = 0; j < times.length; j++) {
        if (times[j] > maxLineTime) {
          maxLineTime = times[j];
        }
      }
    }
    this.lineHeatmapScale_ = d3.scalePow()
      .exponent(0.45)
      .domain([this.MIN_RUN_TIME, maxLineTime || this.MAX_RUN_TIME])
      .range([this.MIN_RUN_COLOR, this.MAX_RUN_COLOR]);
  }

  /** Renders code heatmap. */
  render() {
    let pageContainer = this.parent_.append('div')
      .attr('id', 'heatmap-layout');

    this.renderHelp_();

    let moduleList = pageContainer.append('div')
      .attr('class', 'heatmap-module-list');

    moduleList.append('div')
      .attr('class', 'heatmap-module-header')
      .html('Inspected modules');

    let moduleTooltip = pageContainer.append('div')
      .attr('class', 'content-tooltip content-tooltip-invisible');

    moduleList.selectAll('.heatmap-module-name')
      .data(this.data_.heatmaps)
      .enter()
      .append('a')
      .attr('href', (d) => '#' + d.name)
      .append('div')
      .attr('class', 'heatmap-module-name')
      .style('background-color', (d) => this.heatmapScale_(d.runTime))
      .on('mouseover', (event, d) => this.showModuleTooltip_(
        moduleTooltip, d.runTime, this.data_.runTime, event))
      .on('mouseout', () => this.hideModuleTooltip_(moduleTooltip))
      .append('text')
      .html((d) => d.name);

    this.renderHotspots_(moduleList);

    let codeContainer = pageContainer.append('div')
      .attr('class', 'heatmap-code-container');

    let heatmapContainer = codeContainer.selectAll('div')
      .data(this.data_.heatmaps)
      .enter()
      .append('div')
      .attr('class', 'heatmap-src-file');

    heatmapContainer.append('a')
      .attr('href', (d) => '#' + d.name)
      .attr('class', 'heatmap-src-code-header')
      .attr('id', (d) => d.name)
      .append('text')
      .html((d) => d.name);

    let renderedSources = [];
    for (let i = 0; i < this.data_.heatmaps.length; i++) {
      renderedSources.push(this.renderCode_(this.data_.heatmaps[i], i));
    }

    heatmapContainer.append('div')
      .attr('class', 'heatmap-src-code')
      .append('text')
      .html((d, i) => renderedSources[i].srcCode);

    let codeTooltip = pageContainer.append('div')
      .attr('class', 'content-tooltip content-tooltip-invisible');

    let lineSelector = '.heatmap-src-line-normal, .heatmap-src-line-highlight';
    codeContainer
      .on('mouseover', (event) => {
        let lineEl = event.target && event.target.closest ?
          event.target.closest(lineSelector) : null;
        if (!lineEl || !lineEl.dataset) {
          return;
        }
        let fileIdx = Number(lineEl.dataset.fileIdx);
        let lineIdx = Number(lineEl.dataset.lineIdx);
        this.showCodeTooltip_(
          lineEl, codeTooltip, renderedSources,
          fileIdx, lineIdx, this.data_.runTime, event);
      })
      .on('mouseout', (event) => {
        let lineEl = event.target && event.target.closest ?
          event.target.closest(lineSelector) : null;
        if (!lineEl || (event.relatedTarget &&
            lineEl.contains(event.relatedTarget))) {
          return;
        }
        this.hideCodeTooltip_(lineEl, codeTooltip);
      });

    this.renderLegend_(pageContainer);
  }

  /**
   * Shows tooltip with module running time.
   * @param {Object} tooltip - Tooltip element.
   * @param {number} moduleTime - Module running time.
   * @param {number} totalTime - Total running time.
   * @param {Object} event - Mouse event.
   */
  showModuleTooltip_(tooltip, moduleTime, totalTime, event) {
    let percentage = totalTime ?
      Math.round(10000 * moduleTime / totalTime) / 100 : 0;
    tooltip.attr('class', 'content-tooltip content-tooltip-visible')
      .html('<p><b>Time spent: </b>' +
            Number(moduleTime).toFixed(4) + ' s</p>' +
            '<p><b>Total running time: </b>' +
            Number(totalTime).toFixed(4) + ' s</p>' +
            '<p><b>Percentage: </b>' + percentage + '%</p>');
    common.positionTooltip(tooltip, event.pageX, event.pageY);
  }

  /**
   * Hides tooltip with module running time.
   * @param {Object} tooltip - Tooltip element.
   */
  hideModuleTooltip_(tooltip) {
    tooltip.attr('class', 'content-tooltip content-tooltip-invisible');
  }

  /**
   * Shows tooltip with line running time.
   * @param {Object} element - Highlighted line.
   * @param {Object} tooltip - Tooltip element.
   * @param {Object} sources - Code and code stats.
   * @param {number} fileIndex - Index of source code file.
   * @param {number} lineIndex - Index of line in file.
   * @param {number} totalTime - Module running time.
   * @param {Object} event - Mouse event.
   */
  showCodeTooltip_(
    element, tooltip, sources, fileIndex, lineIndex, totalTime, event) {
    if (!sources[fileIndex].countMap[lineIndex]) {
      return;
    }
    let lineRuntime = sources[fileIndex].timeMap[lineIndex];
    let lineRuncount = sources[fileIndex].countMap[lineIndex];
    let percentage = totalTime ?
      Math.round(10000 * lineRuntime / totalTime) / 100 : 0;
    d3.select(element)
      .classed('heatmap-src-line-normal', false)
      .classed('heatmap-src-line-highlight', true);
    tooltip.attr('class', 'content-tooltip content-tooltip-visible')
      .html('<p><b>Time spent: </b>' +
            Number(lineRuntime).toFixed(4) + ' s</p>' +
            '<p><b>Total running time: </b>' +
            Number(totalTime).toFixed(4) + ' s</p>' +
            '<p><b>Percentage: </b>' + percentage + '%</p>' +
            '<p><b>Run count: </b>' + d3.format(',')(lineRuncount) + '</p>');
    common.positionTooltip(tooltip, event.pageX, event.pageY);
  }

  /**
   * Hides tooltip with line running time.
   * @param {Object} element - Element representing highlighted line.
   * @param {Object} tooltip - Element representing tooltip.
   */
  hideCodeTooltip_(element, tooltip) {
    d3.select(element)
      .classed('heatmap-src-line-highlight', false)
      .classed('heatmap-src-line-normal', true);
    tooltip.attr('class', 'content-tooltip content-tooltip-invisible');
  }

  /**
   * Renders profiled sources.
   * @param {Object} stats - Source code and all code stats.
   * @param {number} [fileIndex] - Index of source code file.
   * @returns {Object}
   */
  renderCode_(stats, fileIndex) {
    let outputCode = [], timeMap = {}, srcIndex = 0, countMap = {};
    for (let i = 0; i < stats.srcCode.length; i++) {
      if (stats.srcCode[i][0] === 'line') {
        let lineNumber = stats.srcCode[i][1], codeLine = stats.srcCode[i][2];
        outputCode.push(
          this.formatSrcLine_(
            lineNumber, codeLine, stats.heatmap[lineNumber],
            fileIndex, srcIndex));
        timeMap[srcIndex] = stats.heatmap[lineNumber];
        countMap[srcIndex] = stats.executionCount[lineNumber];
        srcIndex++;
      } else if (stats.srcCode[i][0] === 'skip') {
        outputCode.push(
          "<div class='heatmap-skip-line'>" + stats.srcCode[i][1] +
          ' lines skipped</div>');
      }
    }
    return {
      'srcCode': outputCode.join(''),
      'timeMap': timeMap,
      'countMap': countMap
    };
  }

  /**
   * Formats a line runtime into compact display time and percentage strings.
   * @static
   * @param {number} seconds - Line runtime in seconds.
   * @param {number} totalTime - Total profiled runtime in seconds.
   * @returns {{time: string, pct: string}}
   */
  static formatTiming_(seconds, totalTime) {
    let time;
    if (seconds >= 1) {
      time = seconds.toFixed(2) + 's';
    } else if (seconds >= 0.01) {
      time = Math.round(seconds * 1000) + 'ms';
    } else if (seconds >= 0.0001) {
      time = (seconds * 1000).toFixed(1) + 'ms';
    } else {
      time = Math.round(seconds * 1e6) + '\u00b5s';
    }
    let pctVal = totalTime > 0 ? Math.round(100 * seconds / totalTime) : 0;
    let pct = pctVal >= 1 ? pctVal + '%' : '';
    return {time: time, pct: pct};
  }

  /**
   * Returns top slowest lines across all inspected modules.
   * @static
   * @param {HeatmapEntry[]} heatmaps - Per-module heatmap entries.
   * @param {number} totalTime - Total profiled runtime in seconds.
   * @param {number} [limit=HOTSPOT_LIMIT] - Max number of hotspots.
   * @returns {Array<{
   *   fileIndex: number,
   *   moduleName: string,
   *   lineNumber: number,
   *   runtime: number,
   *   time: string,
   *   pct: string,
   *   code: string,
   * }>}
   */
  static getTopHotspots_(heatmaps, totalTime, limit = HOTSPOT_LIMIT) {
    let entries = [];
    for (let i = 0; i < heatmaps.length; i++) {
      let hm = heatmaps[i];
      /** @type {Record<number, string>} */
      let codeByLine = {};
      for (let j = 0; j < hm.srcCode.length; j++) {
        let src = hm.srcCode[j];
        if (src[0] === 'line') {
          codeByLine[src[1]] = src[2].trim();
        }
      }
      let lines = Object.keys(hm.heatmap);
      for (let j = 0; j < lines.length; j++) {
        let lineNum = Number(lines[j]);
        let runtime = hm.heatmap[lines[j]];
        if (runtime > 0) {
          let fmt = CodeHeatmap.formatTiming_(runtime, totalTime);
          entries.push({
            fileIndex: i,
            moduleName: hm.name,
            lineNumber: lineNum,
            runtime: runtime,
            time: fmt.time,
            pct: fmt.pct,
            code: codeByLine[lineNum] || '',
          });
        }
      }
    }
    entries.sort((a, b) => (
      (b.runtime - a.runtime) ||
      (a.fileIndex - b.fileIndex) ||
      (a.lineNumber - b.lineNumber)));
    return entries.slice(0, limit);
  }

  /**
   * Renders clickable top slowest lines in the left sidebar.
   * @param {any} moduleList - D3 selection for the left sidebar.
   */
  renderHotspots_(moduleList) {
    let hotspots = CodeHeatmap.getTopHotspots_(
      this.data_.heatmaps, this.data_.runTime);
    if (hotspots.length === 0) {
      return;
    }
    let multiModule = this.data_.heatmaps.length > 1;
    moduleList.append('div')
      .attr('class', 'heatmap-module-header heatmap-hotspots-header')
      .text('Top hotspots');

    let items = moduleList.selectAll('.heatmap-hotspot-link')
      .data(hotspots)
      .enter()
      .append('a')
      .attr('class', 'heatmap-hotspot-link')
      .attr('href', (d) => '#heatmap-line-' + d.fileIndex + '-' + d.lineNumber)
      .on('click', (event, d) => {
        if (typeof document === 'undefined' ||
            typeof document.getElementById !== 'function') {
          return;
        }
        let targetId = 'heatmap-line-' + d.fileIndex + '-' + d.lineNumber;
        let el = document.getElementById(targetId);
        if (!el) {
          return;
        }
        if (event && typeof event.preventDefault === 'function') {
          event.preventDefault();
        }
        if (typeof el.scrollIntoView === 'function') {
          el.scrollIntoView({block: 'center', behavior: 'smooth'});
        }
        this.parent_.selectAll('.heatmap-src-line-selected')
          .classed('heatmap-src-line-selected', false)
          .classed('heatmap-src-line-jump', false);
        moduleList.selectAll('.heatmap-hotspot-active')
          .classed('heatmap-hotspot-active', false);
        if (event && event.currentTarget) {
          d3.select(event.currentTarget).select('.heatmap-hotspot-item')
            .classed('heatmap-hotspot-active', true);
        }
        el.classList.remove('heatmap-src-line-jump');
        void el.offsetWidth;
        el.classList.add('heatmap-src-line-selected', 'heatmap-src-line-jump');
      })
      .append('div')
      .attr('class', 'heatmap-hotspot-item')
      .style('border-left-color', (d) => this.lineHeatmapScale_(d.runtime));

    let meta = items.append('div')
      .attr('class', 'heatmap-hotspot-meta');
    meta.append('span')
      .attr('class', 'heatmap-hotspot-loc')
      .text((d) => {
        if (multiModule) {
          let base = d.moduleName.split(/[\\/]/).pop() || d.moduleName;
          return base + ':' + d.lineNumber;
        }
        return 'Line ' + d.lineNumber;
      });
    meta.append('span')
      .attr('class', 'heatmap-hotspot-time')
      .text((d) => d.pct ? (d.time + ' ' + d.pct) : d.time);

    items.append('div')
      .attr('class', 'heatmap-hotspot-code')
      .text((d) => d.code);
  }

  /**
   * Formats single line of source code.
   * @param {number} lineNumber - Line number in code browser.
   * @param {string} codeLine - Current line of source code.
   * @param {number} lineRuntime - Line runtime.
   * @param {number} [fileIndex] - Index of source code file.
   * @param {number} [lineIndex] - Index of line in file.
   * @returns {string}
   */
  formatSrcLine_(lineNumber, codeLine, lineRuntime, fileIndex, lineIndex) {
    let highlightedLine = hljs.highlight(
      codeLine, {language: 'python'}).value;
    let backgroundColor = lineRuntime ?
      this.lineHeatmapScale_(lineRuntime) : '';
    let idAttr = fileIndex !== undefined ?
      " id='heatmap-line-" + fileIndex + '-' + lineNumber + "'" : '';
    let dataAttrs = (fileIndex !== undefined && lineIndex !== undefined) ?
      " data-file-idx='" + fileIndex + "' data-line-idx='" + lineIndex + "'" :
      '';
    return (
      "<div class='heatmap-src-line-normal'" + idAttr + dataAttrs +
          " style='background-color: " + backgroundColor + "'>" +
      "<div class='heatmap-src-line-number'>" + lineNumber + '</div>' +
      "<div class='heatmap-src-line-code'>" + highlightedLine + '</div>' +
      '</div>');
  }

  /**
   * Renders code heatmap metadata legend.
   * @param {any} parent - Parent layout container.
   */
  renderLegend_(parent) {
    let html =
      '<p><b>Object name:</b> ' + this.data_.objectName + '</p>' +
      '<p><b>Run time:</b> ' +
      Number(this.data_.runTime).toFixed(4) + ' s</p>' +
      '<p><b>Modules:</b> ' + this.data_.heatmaps.length + '</p>';
    if (this.data_.timestamp) {
      html += '<p><b>Timestamp:</b> ' +
        common.formatTimestamp(this.data_.timestamp) + '</p>';
    }
    parent.append('div')
      .attr('class', 'heatmap-legend')
      .append('div')
      .attr('class', 'content-legend')
      .html(html);
  }

  /** Renders code heatmap help. */
  renderHelp_() {
    this.parent_.append('div')
      .attr('class', 'tabhelp inactive-tabhelp')
      .html(this.HELP_MESSAGE);
  }
}

/**
 * Renders code heatmap and attaches it to the parent.
 * @param {CodeHeatmapStats} data - Data for code heatmap rendering.
 * @param {any} parent - Code heatmap parent element.
 */
function renderCodeHeatmap(data, parent) {
  let heatmap = new CodeHeatmap(parent, data);
  heatmap.render();
}

module.exports = {
  'CodeHeatmap': CodeHeatmap,
  'renderCodeHeatmap': renderCodeHeatmap,
};
