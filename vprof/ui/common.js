/**
 * @file Module for common UI functions.
 */

'use strict';

/**
 * Truncates string if length is greater than maxLength.
 * @param {string} s - Input string.
 * @param {number} maxLength - Length of the output string.
 * @param {boolean} front - Whether append ellipsis at the start or at the end
 *                          of the string.
 * @returns {string}
 */
function shortenString(s, maxLength, front) {
  if (s.length <= maxLength) {
    return s;
  }
  if (front) {
    return '...' + s.slice(s.length - maxLength + 3);
  }
  return s.slice(0, maxLength - 3) + '...';
}

/**
 * Converts UNIX timestamp to string with specified format.
 * @param {number} timestamp - UNIX timestamp.
 * @returns {string}
 */
function formatTimestamp(timestamp) {
  let lt = new Date(timestamp * 1000);
  let pad = (n) => String(n).padStart(2, '0');
  return (
    pad(lt.getHours()) + ':' + pad(lt.getMinutes()) + ':' +
    pad(lt.getSeconds()) + ' ' +
    (lt.getMonth() + 1) + '/' + lt.getDate() + '/' + lt.getFullYear());
}

/**
 * Positions a tooltip near (x, y), flipping above/left when it would overflow
 * the visible viewport.
 * @param {any} tooltip - D3 selection for the tooltip element.
 * @param {number} x - Anchor X coordinate in page pixels.
 * @param {number} y - Anchor Y coordinate in page pixels.
 */
function positionTooltip(tooltip, x, y) {
  let offset = 12;
  let margin = 8;
  let left = x + offset;
  let top = y + offset;
  let node = tooltip.node ? tooltip.node() : null;
  if (node && typeof window !== 'undefined') {
    let width = node.offsetWidth || 0;
    let height = node.offsetHeight || 0;
    let maxX = (window.scrollX || 0) + window.innerWidth - margin;
    let maxY = (window.scrollY || 0) + window.innerHeight - margin;
    if (left + width > maxX) {
      left = Math.max(margin, x - width - offset);
    }
    if (top + height > maxY) {
      top = Math.max(margin, y - height - offset);
    }
  }
  tooltip.style('left', left + 'px').style('top', top + 'px');
}

/**
 * Escapes angle brackets for safe HTML tooltip/table interpolation.
 * @param {string} s - Input string.
 * @returns {string}
 */
function escapeHtml(s) {
  return s.replace(/</g, '&lt;').replace(/>/g, '&gt;');
}

/**
 * Compacts Python co_qualname by removing noisy .<locals>. segments.
 * @param {string} name - Raw function name or qualname.
 * @returns {string}
 */
function formatFuncName(name) {
  return name.replace(/\.<locals>\./g, '.');
}

module.exports = {
  'escapeHtml': escapeHtml,
  'formatFuncName': formatFuncName,
  'shortenString': shortenString,
  'formatTimestamp': formatTimestamp,
  'positionTooltip': positionTooltip,
};
