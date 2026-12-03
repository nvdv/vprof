/**
 * @file Page rendering module.
 */

'use strict';
const d3 = require('d3');
const codeHeatmapModule = require('./code_heatmap.js');
const flameGraphModule = require('./flame_graph.js');
const memoryStatsModule = require('./memory_stats.js');
const profilerModule = require('./profiler.js');

const JSON_URI = 'profile';
const POLL_INTERVAL = 100;  // msec

/**
 * Creates empty div with specified ID.
 * @param {string} id - div ID.
 */
function createTabContent_(id) {
  return d3.select('body')
    .append('div')
    .attr('class', 'main-tab-content')
    .attr('id', id);
}

/**
 *  Creates flame graph tab header with specified status and
 *  appends it to the parent node.
 *  @param {Object} parent - Parent element to append tab to.
 *  @param {string} status - Specified tab status.
 */
function createFlameGraphTab_(parent, status) {
  parent.append('li')
    .attr('class', status)
    .text('Flame graph')
    .on('click', (event) => {
      d3.selectAll('li')
        .attr('class', 'main-tab-not-selected');
      d3.select(event.currentTarget)
        .attr('class', 'main-tab-selected');
      showTab_('flame-graph-tab');
    });
}

/**
 *  Creates memory stats tab header with specified status and
 *  appends it to the parent node.
 *  @param {Object} parent - Parent element to append tab to.
 *  @param {string} status - Specified tab status.
 */
function createMemoryChartTab_(parent, status) {
  parent.append('li')
    .attr('class', status)
    .text('Memory stats')
    .on('click', (event) => {
      d3.selectAll('li')
        .attr('class', 'main-tab-not-selected');
      d3.select(event.currentTarget)
        .attr('class', 'main-tab-selected');
      showTab_('memory-chart-tab');
    });
}

/**
 *  Creates code heatmap tab header with specified status and
 *  appends it to the parent node.
 *  @param {Object} parent - Parent element to append tab to.
 *  @param {string} status - Specified tab status.
 */
function createCodeHeatmapTab_(parent, status) {
  parent.append('li')
    .attr('class', status)
    .text('Code heatmap')
    .on('click', (event) => {
      d3.selectAll('li')
        .attr('class', 'main-tab-not-selected');
      d3.select(event.currentTarget)
        .attr('class', 'main-tab-selected');
      showTab_('code-heatmap-tab');
    });
}

/**
 *  Creates profiler tab header with specified status and
 *  appends it to the parent node.
 *  @param {Object} parent - Parent element to append tab to.
 *  @param {string} status - Specified tab status.
 */
function createProfilerTab_(parent, status) {
  parent.append('li')
    .attr('class', status)
    .text('Profiler')
    .on('click', (event) => {
      d3.selectAll('li')
        .attr('class', 'main-tab-not-selected');
      d3.select(event.currentTarget)
        .attr('class', 'main-tab-selected');
      showTab_('profiler-tab');
    });
}

/**
 * Renders stats page.
 * @param {VprofProfilePayload} data - Data for page rendering.
 */
function renderPage(data) {
  // Remove all existing tabs and their content
  // in case if user is refreshing main page.
  d3.select('body').selectAll('*').remove();

  let tabHeader = d3.select('body')
    .append('ul')
    .attr('class', 'main-tab-header');

  let helpButton = tabHeader.append('div')
    .attr('class', 'help-button')
    .attr('title', 'Help (h)')
    .text('?');

  let props = Object.keys(data);
  props.sort();
  for (let i = 0; i < props.length; i++) {
    let status = (i === 0) ? 'main-tab-selected' : 'main-tab-not-selected';
    let displayClass = (i === 0) ? 'active-tab' : 'inactive-tab';
    switch (props[i]) {
    case 'c': {
      if (data.c) {
        createFlameGraphTab_(tabHeader, status);
        let flameGraph = createTabContent_('flame-graph-tab');
        flameGraphModule.renderFlameGraph(data.c, flameGraph);
        flameGraph.classed(displayClass, true);
      }
      break;
    }
    case 'm': {
      if (data.m) {
        createMemoryChartTab_(tabHeader, status);
        let memoryChart = createTabContent_('memory-chart-tab');
        memoryStatsModule.renderMemoryStats(data.m, memoryChart);
        memoryChart.classed(displayClass, true);
      }
      break;
    }
    case 'h': {
      if (data.h) {
        createCodeHeatmapTab_(tabHeader, status);
        let codeHeatmap = createTabContent_('code-heatmap-tab');
        codeHeatmapModule.renderCodeHeatmap(data.h, codeHeatmap);
        codeHeatmap.classed(displayClass, true);
      }
      break;
    }
    case 'p': {
      if (data.p) {
        createProfilerTab_(tabHeader, status);
        let profilerOutput = createTabContent_('profiler-tab');
        profilerModule.renderProfilerOutput(data.p, profilerOutput);
        profilerOutput.classed(displayClass, true);
      }
      break;
    }
    }
  }

  document.addEventListener(
    'click', (event) => handleHelpDisplay(event, helpButton));
  document.addEventListener('keydown', handleHelpKeydown);
}

/** Toggles help overlay on the active tab. */
function toggleActiveHelp_() {
  let helpActiveTab = d3.select('.active-tab .tabhelp');
  helpActiveTab.classed(
    'active-tabhelp', !helpActiveTab.classed('active-tabhelp'))
    .classed('inactive-tabhelp', !helpActiveTab.classed('inactive-tabhelp'));
}

/**
  * Handles tab help display.
  * @param {Object} event - Mouse click event.
  * @param {Object} helpButton - Help button element.
  */
function handleHelpDisplay(event, helpButton) {
  if (event.target === helpButton.node()) {
    toggleActiveHelp_();
  }
}

/**
  * Handles keyboard shortcuts ('h' to toggle, 'Escape' to close) for tab help.
  * @param {any} event - Keyboard event.
  */
function handleHelpKeydown(event) {
  if (event.ctrlKey || event.metaKey || event.altKey) {
    return;
  }
  if (event.key === 'h' || event.key === 'H') {
    toggleActiveHelp_();
  } else if (event.key === 'Escape') {
    d3.select('.active-tab .tabhelp')
      .classed('active-tabhelp', false)
      .classed('inactive-tabhelp', true);
  }
}

/**
  * Makes tab specified by tabId active.
  * @param {string} tabId - Next active tab identifier.
  */
function showTab_(tabId) {
  d3.selectAll('.main-tab-content')
    .classed('active-tab', false)
    .classed('inactive-tab', true);
  d3.select('#' + tabId)
    .classed('active-tab', true)
    .classed('inactive-tab', false);
}

/** Makes request to server and renders page with received data. */
function main() {
  let progressIndicator = d3.select('body')
    .append('div')
    .attr('id', 'main-progress-indicator');
  progressIndicator.append('div')
    .attr('class', 'progress-spinner');
  let statusText = progressIndicator.append('div')
    .attr('class', 'progress-status')
    .text('Waiting for profile data\u2026');
  let origin = (typeof window !== 'undefined' && window.location &&
    window.location.origin && window.location.origin !== 'null')
    ? window.location.origin : '';
  if (origin) {
    progressIndicator.append('div')
      .attr('class', 'progress-hint')
      .text('Listening on ' + origin);
  }

  let timerId = setInterval(() => {
    d3.json(JSON_URI).then((data) => {
      if (data && Object.keys(data).length !== 0) {
        progressIndicator.remove();
        clearInterval(timerId);
        renderPage(data);
      } else {
        statusText.text('Waiting for profile data\u2026');
      }
    }).catch(() => {
      statusText.text('Connection lost \u2014 retrying\u2026');
    });
  }, POLL_INTERVAL);
}

if (typeof window !== 'undefined' && typeof document !== 'undefined') {
  main();
}

module.exports = {
  'renderPage': renderPage,
  'handleHelpDisplay': handleHelpDisplay,
  'handleHelpKeydown': handleHelpKeydown,
  'showTab_': showTab_,
  'main': main,
};
