// The browser shell around progress.js: holds progress in memory and saves
// it to localStorage on every change.
import { parseProgress, setDone, setLast, resetProgress, EMPTY } from './progress.js';

const KEY = 'tutorials.progress.v1';

/** @returns {string | null} */
function load() {
	try {
		return localStorage.getItem(KEY);
	} catch {
		return null;
	}
}

export const progress = $state({ value: typeof localStorage === 'undefined' ? EMPTY : parseProgress(load()) });

/** @param {import('./progress.js').Progress} next */
function save(next) {
	progress.value = next;
	try {
		localStorage.setItem(KEY, JSON.stringify(next));
	} catch {
		// Storage full or blocked (private mode): progress still works for this visit.
	}
}

/** Mark lesson KEY learned (or not). @param {string} key @param {boolean} done */
export function markDone(key, done) {
	save(setDone(progress.value, key, done, Date.now()));
}

/** Remember KEY as the last lesson opened. @param {string} key */
export function markOpened(key) {
	if (progress.value.last !== key) save(setLast(progress.value, key));
}

/** Forget progress in SUBJECT, or everywhere when it is ''. @param {string} subject */
export function resetAll(subject) {
	save(resetProgress(progress.value, subject));
}
