/**
 * @file Module for common UI functions.
 */

'use strict';

/**
 * Shortens a filesystem path for display without breaking mid-segment.
 * Strips site-packages / stdlib prefixes and trims deep user paths to trailing
 * segments.
 * @param {string} filePath - Raw path or pseudo-filename (e.g. '~', '<frozen>').
 * @param {number} [maxSegments=3] - Max trailing segments for user paths.
 * @returns {string}
 */
function shortenPath(filePath, maxSegments = 3) {
  if (!filePath || filePath === '~' ||
      (filePath.startsWith('<') && filePath.endsWith('>'))) {
    return filePath;
  }
  let sep = filePath.includes('\\') && !filePath.includes('/') ? '\\' : '/';
  let norm = filePath.replace(/\\/g, '/');

  let pkgMatch = norm.match(/(?:^|\/)(?:site|dist)-packages\/(.+)$/);
  if (pkgMatch) {
    return pkgMatch[1].split('/').join(sep);
  }
  let stdlibMatch = norm.match(
    /(?:^|\/)(?:lib\/python\d+\.\d+|Lib)\/(.+)$/);
  if (stdlibMatch) {
    return stdlibMatch[1].split('/').join(sep);
  }

  let parts = norm.split('/').filter(Boolean);
  if (parts.length > maxSegments) {
    return '\u2026' + sep + parts.slice(-maxSegments).join(sep);
  }
  return filePath;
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
  'shortenPath': shortenPath,
  'formatTimestamp': formatTimestamp,
  'positionTooltip': positionTooltip,
};
