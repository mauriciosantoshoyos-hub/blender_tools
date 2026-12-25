// The browser shell around prefs.js: theme and text size, saved per browser.
import { THEME_KEY, FONT_KEY, FONT_DEFAULT, resolveTheme, stepFont } from './prefs.js';

/** @param {string} key */
function read(key) {
	try {
		return localStorage.getItem(key) ?? '';
	} catch {
		return '';
	}
}
/** @param {string} key @param {string} value */
function write(key, value) {
	try {
		localStorage.setItem(key, value);
	} catch {
		// Not saved (storage blocked); the choice still applies to this visit.
	}
}

export const prefs = $state({
	theme: typeof localStorage === 'undefined' ? 'auto' : read(THEME_KEY) || 'auto',
	font: Number(typeof localStorage === 'undefined' ? '' : read(FONT_KEY)) || FONT_DEFAULT
});

/** Apply and save the theme CHOICE ('auto', 'light' or 'dark'). @param {string} choice */
export function setTheme(choice) {
	prefs.theme = choice;
	write(THEME_KEY, choice);
	document.documentElement.dataset.theme = resolveTheme(choice, matchMedia('(prefers-color-scheme: dark)').matches);
}

/** Grow or shrink the text by DELTA points (0 resets). @param {number} delta */
export function changeFont(delta) {
	prefs.font = stepFont(prefs.font, delta);
	write(FONT_KEY, String(prefs.font));
	document.documentElement.style.fontSize = prefs.font === FONT_DEFAULT ? '' : prefs.font + 'px';
}
