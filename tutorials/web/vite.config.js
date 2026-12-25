// Core file. SvelteKit 3 is configured here; svelte.config.js no longer exists.
import { sveltekit } from '@sveltejs/kit/vite';
import adapter from '@sveltejs/adapter-static';
import { defineConfig } from 'vite';

const backend = 'http://127.0.0.1:' + (process.env.API_PORT || '8081');

export default defineConfig({
	plugins: [sveltekit({ adapter: adapter({ fallback: 'index.html' }) })],
	server: { proxy: { '/api': backend } }
});
