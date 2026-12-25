// Theme and text-size choices, kept in localStorage per browser. app.html
// applies the same keys before the page draws; keep the two in step.

export const THEME_KEY = 'tutorials.theme';
export const FONT_KEY = 'tutorials.font';
export const FONT_DEFAULT = 16;
export const FONT_MIN = 12;
export const FONT_MAX = 26;

/** @typedef {'auto' | 'light' | 'dark'} Theme */

/**
 * Return the theme to draw for a saved CHOICE.
 * @param {string} choice what the reader picked ('auto', 'light', 'dark' or anything else)
 * @param {boolean} systemDark whether the system prefers dark
 * @returns {'light' | 'dark'}
 */
export function resolveTheme(choice, systemDark) {
	if (choice === 'light' || choice === 'dark') return choice;
	return systemDark ? 'dark' : 'light';
}

/**
 * Return the text size after a step of DELTA points, kept in range.
 * @param {number} size the current size in px
 * @param {number} delta +1 or −1 (A+ / A−), or 0 to reset
 * @returns {number}
 */
export function stepFont(size, delta) {
	if (delta === 0) return FONT_DEFAULT;
	return Math.min(FONT_MAX, Math.max(FONT_MIN, size + delta));
}
