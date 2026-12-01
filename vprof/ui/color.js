/**
 * @file Module for coloring functions by code origin.
 */

'use strict';

const CODE_CATEGORIES = [
  {id: 'user', label: 'User code', color: '#e0ad42', text: '#2c3539'},
  {id: 'third_party', label: 'Third-party', color: '#ce5d4e', text: '#fffdf6'},
  {id: 'stdlib', label: 'Stdlib', color: '#6eb6a6', text: '#2c3539'},
  {id: 'builtin', label: 'Builtins', color: '#5274b2', text: '#fffdf6'},
];

const BY_ID = Object.fromEntries(CODE_CATEGORIES.map((c) => [c.id, c]));

/**
 * Returns fill color for a code-origin category.
 * @param {string | undefined} category - Code origin id.
 * @returns {string}
 */
function getColor(category) {
  return ((category && BY_ID[category]) || CODE_CATEGORIES[0]).color;
}

/**
 * Returns contrasting text color for a code-origin category.
 * @param {string | undefined} category - Code origin id.
 * @returns {string}
 */
function getTextColor(category) {
  return ((category && BY_ID[category]) || CODE_CATEGORIES[0]).text;
}

/**
 * Returns HTML for the shared code-origin color legend.
 * @returns {string}
 */
function getColorLegendHtml() {
  let items = CODE_CATEGORIES.map((c) => (
    '<span class="color-legend-item">' +
    '<span class="color-legend-swatch" style="background:' +
    c.color + '"></span>' + c.label + '</span>'
  )).join('');
  return '<div class="color-legend">' + items + '</div>';
}

module.exports = {
  'CODE_CATEGORIES': CODE_CATEGORIES,
  'getColor': getColor,
  'getTextColor': getTextColor,
  'getColorLegendHtml': getColorLegendHtml,
};
