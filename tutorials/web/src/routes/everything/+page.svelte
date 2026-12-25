<!-- Everything in Blender: each tool, node and modifier with a line about it
     and the lesson that explains it. -->
<script>
	import { page } from '$app/state';
	import { api } from '#lib/api.js';
	import { findParts } from '#lib/parts.js';

	/** @type {{ version: string, groups: import('#lib/parts.js').PartGroup[] } | null} */
	let all = $state.raw(null);
	let error = $state('');
	let q = $state(page.url.searchParams.get('q') ?? '');
	/** @type {Record<string, boolean>} */
	let open = $state({});
	const LIMIT = 60;
	api('GET', '/api/parts').then((r) => (all = r)).catch((e) => (error = e.message));
	let found = $derived(all ? findParts(all.groups, q) : []);
	let count = $derived(found.reduce((n, g) => n + g.items.length, 0));
	let searching = $derived(q.trim() !== '');
</script>

<h1>Everything in Blender{all ? ' ' + all.version : ''}</h1>
<p class="muted">Every tool, node, modifier and setting type, each with a line about it. Click one to go to the lesson that explains the idea behind it.</p>
<!-- svelte-ignore a11y_autofocus -->
<input class="find" type="search" placeholder="Try: voronoi, mirror, bake, wind" bind:value={q} autofocus aria-label="Find a part of Blender" />
{#if error}<p class="error">{error}</p>{:else if !all}<p class="muted">Loading…</p>{:else}
	<p class="small muted" aria-live="polite">{count.toLocaleString()} {count === 1 ? 'thing' : 'things'}{searching ? ` for “${q.trim()}”` : ` in ${found.length} groups`}</p>
	{#if !searching}
		<nav class="jump" aria-label="Groups">{#each all.groups as g (g.id)}<a class="pill" href="#g-{g.id}">{g.title} <span class="muted small">{g.items.length}</span></a>{/each}</nav>
	{/if}
	{#each found as g (g.id)}
		{@const some = open[g.id] || searching ? g.items.slice(0, searching && !open[g.id] ? LIMIT : g.items.length) : g.items.slice(0, 12)}
		<section id="g-{g.id}">
			<h2>{g.title} <span class="small muted">{g.items.length}</span></h2>
			<p class="muted small">{g.note}</p>
			<ul>
				{#each some as [name, text, lesson] (name)}<li><a href="/learn/{lesson}"><strong>{name}</strong><span class="small">{text}</span></a></li>{/each}
			</ul>
			{#if some.length < g.items.length}<button onclick={() => (open[g.id] = true)}>Show all {g.items.length}</button>{/if}
		</section>
	{/each}
{/if}

<style>
	.find { width: 100%; font-size: 1.15rem; padding: 0.7rem 1rem; }
	.jump { display: flex; flex-wrap: wrap; gap: 0.35rem; }
	section { margin-top: 1.8rem; scroll-margin-top: 4rem; }
	h2 { margin: 0; }
	section p { margin: 0 0 0.6rem; }
	ul { list-style: none; margin: 0 0 0.6rem; padding: 0; display: grid; grid-template-columns: repeat(auto-fill, minmax(16rem, 1fr)); gap: 0.45rem; }
	li { margin: 0; }
	li a { display: grid; gap: 0.1rem; align-content: start; height: 100%; padding: 0.5rem 0.75rem; border: 1px solid var(--line); border-radius: 10px; background: var(--panel); color: var(--text); }
	li a:hover { border-color: var(--accent); text-decoration: none; }
	li span { color: var(--muted); }
</style>
