<!-- Search every lesson. -->
<script>
	import { api } from '#lib/api.js';
	import { page } from '$app/state';
	import { goto } from '$app/navigation';

	let q = $state(page.url.searchParams.get('q') ?? '');
	/** @type {any[]} */
	let results = $state([]);
	let searched = $state('');
	let error = $state('');
	let timer = 0;

	/** @param {string} text */
	async function run(text) {
		const t = text.trim();
		if (!t) {
			results = [];
			searched = '';
			return;
		}
		try {
			const r = await api('GET', '/api/search?limit=20&q=' + encodeURIComponent(t));
			results = r.results;
			searched = t;
			error = '';
			goto('?q=' + encodeURIComponent(t), { replaceState: true, keepFocus: true, noScroll: true });
		} catch (e) {
			error = /** @type {Error} */ (e).message;
		}
	}
	$effect(() => {
		const t = q;
		clearTimeout(timer);
		timer = setTimeout(() => run(t), 250);
		return () => clearTimeout(timer);
	});
</script>

<div style="max-width: 46rem; margin: 0 auto">
	<h1>Search</h1>
	<!-- svelte-ignore a11y_autofocus -->
	<input class="big" type="search" placeholder="e.g. soft shadows, bevel, elbow, smoke" bind:value={q} autofocus aria-label="Search lessons" />
	{#if error}<p class="error">{error}</p>{/if}
	{#if searched && results.length === 0}<p class="muted">No lessons match “{searched}”.</p>{/if}
	<ul class="results">
		{#each results as r (r.subject + r.unit + r.lesson)}
			<li>
				<a href="/learn/{r.subject}/{r.unit}/{r.lesson}"><strong>{r.title}</strong></a>
				<span class="small muted"> · {r.subject_title} › {r.unit_title}</span>
				<div class="small muted">{r.snippet}</div>
			</li>
		{/each}
	</ul>
</div>

<style>
	.big { width: 100%; font-size: 1.1rem; padding: 0.65rem 0.9rem; margin-bottom: 1rem; }
	.results { list-style: none; padding: 0; margin: 0; display: grid; gap: 0.8rem; }
</style>
