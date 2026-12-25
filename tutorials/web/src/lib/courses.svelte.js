// The course outline (every subject, unit and lesson title), fetched once
// from /api/subjects and shared by the pages.
import { api } from './api.js';

/** @type {{ list: import('./progress.js').SubjectOutline[] | null, error: string }} */
export const courses = $state({ list: null, error: '' });

let pending = /** @type {Promise<void> | null} */ (null);

/** Load the outline unless it is loaded or loading; FORCE reloads it. @param {boolean} [force] */
export function loadCourses(force = false) {
	if (pending && !force) return pending;
	courses.error = '';
	pending = api('GET', '/api/subjects')
		.then((r) => {
			courses.list = r.subjects;
		})
		.catch((e) => {
			courses.error = e.message;
			pending = null;
		});
	return pending;
}

/** Return the subject with ID from the loaded outline. @param {string} id */
export function findSubject(id) {
	return courses.list?.find((s) => s.id === id) ?? null;
}
