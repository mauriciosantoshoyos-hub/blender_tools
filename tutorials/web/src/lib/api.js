// Core file. Every request to the server goes through api().
import { session } from './session.svelte.js';

/**
 * @param {string} method
 * @param {string} path starts with /api/
 * @param {unknown} [body] sent as JSON
 */
export async function api(method, path, body) {
	let res;
	try {
		res = await fetch(path, {
			method,
			headers: body === undefined ? {} : { 'Content-Type': 'application/json' },
			body: body === undefined ? undefined : JSON.stringify(body)
		});
	} catch {
		throw new Error('You are offline. Check your connection and try again');
	}
	const data = await res.json().catch(() => ({}));
	if (res.status === 401 && path !== '/api/login') session.user = null;
	if (!res.ok) throw new Error(data.error || 'Something went wrong');
	return data;
}
