<!-- One path: its lessons in order, with progress. -->
<script>
	import { page } from '$app/state';
	import { figure } from '#lib/figure.js';
	import { courses, loadCourses } from '#lib/courses.svelte.js';
	import { progress } from '#lib/progress.svelte.js';
	import { PATHS, pathSteps } from '#lib/paths.js';

	loadCourses();
	let path = $derived(PATHS.find((p) => p.id === page.params.path));
	let steps = $derived(path && courses.list ? pathSteps(path, courses.list) : []);
	let next = $derived(steps.find((s) => !(s.key in progress.value.done)));
</script>

{#if !path}
	<h1>Path not found</h1>
	<p><a href="/">See all paths</a></p>
{:else}
	<div class="narrow">
		<div class="head">
			<img src={figure(path.picture)} alt="" width="720" height="450" />
			<div>
				<h1>{path.icon} {path.title}</h1>
				<p>{path.says}</p>
				{#if next}<a class="pill go" href="/learn/{next.key}?path={path.id}">{next === steps[0] ? 'Start' : 'Continue'}: {next.title} →</a>
				{:else if steps.length}<span class="pill done">You've learned all of it 🎉</span>{/if}
			</div>
		</div>
		{#if courses.error}<p class="error">{courses.error}</p>{/if}
		<ol>
			{#each steps as s, i (s.key)}
				{@const isDone = s.key in progress.value.done}
				<li style="--h: {s.hue}"><a class="card" href="/learn/{s.key}?path={path.id}"><span class="n" class:isDone>{isDone ? '✓' : i + 1}</span><span><strong>{s.title}</strong><br /><span class="small muted">{s.course}</span></span></a></li>
			{/each}
		</ol>
	</div>
{/if}

<style>
	.narrow { max-width: 50rem; margin: 0 auto; }
	.head { display: grid; grid-template-columns: 1fr 1.2fr; gap: 1.2rem; align-items: center; margin-bottom: 1.2rem; }
	.head img { width: 100%; height: auto; border-radius: 14px; }
	.head h1 { margin: 0; }
	.go { background: var(--accent); color: #fff; font-weight: 600; padding: 0.45rem 0.95rem; }
	ol { list-style: none; padding: 0; margin: 0; display: grid; gap: 0.5rem; }
	li a { display: flex; gap: 0.8rem; align-items: center; color: var(--text); padding: 0.6rem 0.9rem; }
	li a:hover { text-decoration: none; border-color: hsl(var(--h) 70% 52%); }
	.n { flex: none; display: grid; place-items: center; width: 2rem; height: 2rem; border-radius: 50%; border: 2px solid hsl(var(--h) 70% 52%); font-weight: 700; }
	.isDone { background: hsl(var(--h) 70% 48%); color: #fff; }
	@media (max-width: 40rem) { .head { grid-template-columns: 1fr; } }
</style>
