// Core file. Caches only the app's own files, never /api answers, so nothing
// private stays on the device after sign-out.
import { immutable, assets } from '$app/manifest';
import { version } from '$app/env';
import { self } from '$app/service-worker';

const cacheName = 'app-' + version;
const files = [...immutable, ...assets].map((f) => new URL(f.path, self.location.origin + '/').pathname);

self.addEventListener('install', (event) => {
	event.waitUntil(
		caches.open(cacheName).then((c) => c.addAll(['/', ...files])).then(() => self.skipWaiting())
	);
});

self.addEventListener('activate', (event) => {
	event.waitUntil(
		caches
			.keys()
			.then((keys) => Promise.all(keys.filter((k) => k !== cacheName).map((k) => caches.delete(k))))
			.then(() => self.clients.claim())
	);
});

self.addEventListener('fetch', (event) => {
	const url = new URL(event.request.url);
	if (event.request.method !== 'GET' || url.origin !== self.location.origin) return;
	if (url.pathname.startsWith('/api/')) return;
	if (event.request.mode === 'navigate') {
		event.respondWith(fetch(event.request).catch(() => caches.match('/')));
	} else if (files.includes(url.pathname)) {
		event.respondWith(caches.match(event.request).then((hit) => hit || fetch(event.request)));
	}
});
