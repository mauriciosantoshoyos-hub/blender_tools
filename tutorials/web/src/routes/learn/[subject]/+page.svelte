<!-- A course's overview: a map of every section (stage), unit and lesson with
     progress, so any part is one click away. Branch tracks are drawn off the
     main line after the unit they start from. -->
<script>
	import { page } from '$app/state';
	import Ring from '#lib/Ring.svelte';
	import { courses, loadCourses, findSubject } from '#lib/courses.svelte.js';
	import { progress, resetAll } from '#lib/progress.svelte.js';
	import { subjectCount, unitCount, percent, nextLesson, groupStages, lessonKey } from '#lib/progress.js';

	loadCourses();
	let s = $derived(courses.list ? findSubject(page.params.subject ?? '') : null);
	let done = $derived(progress.value.done);
	let main = $derived(s ? s.units.filter((u) => u.track === s.tracks[0].id) : []);
	let groups = $derived(groupStages(main));
	let next = $derived(s ? nextLesson(s, done) : null);
	let count = $derived(s ? subjectCount(s, done) : { done: 0, total: 0 });

	/** @param {string} unitId */
	const branchesAfter = (unitId) => (s ? s.tracks.filter((t) => t.from === unitId) : []);
	/** @param {string} trackId */
	const trackUnits = (trackId) => (s ? s.units.filter((u) => u.track === trackId) : []);

	function reset() {
		if (s && confirm(`Clear your progress in ${s.title}?`)) resetAll(s.id);
	}
	$effect(() => {
		// Jump to #u-unit links from other lessons once the map exists.
		if (s && location.hash) document.getElementById(location.hash.slice(1))?.scrollIntoView({ block: 'center' });
	});
</script>

{#snippet unitRow(/** @type {any} */ u)}
	{@const c = unitCount(s.id, u, done)}
	{@const p = percent(c)}
	<li class="unit" id="u-{u.id}">
		<span class="node" class:full={p === 100} style="--p: {p}">{p === 100 ? '✓' : ''}</span>
		<div class="body">
			<div class="row">
				<a class="utitle" href="/learn/{s.id}/{u.id}/{u.lessons[0].id}">{u.title}</a>
				<span class="small muted">{c.done}/{c.total}</span>
			</div>
			<div class="small muted">{u.summary}</div>
			<div class="lessons">
				{#each u.lessons as l (l.id)}
					{@const isDone = lessonKey(s.id, u.id, l.id) in done}
					<a class="pill" class:done={isDone} href="/learn/{s.id}/{u.id}/{l.id}">{isDone ? '✓ ' : ''}{l.title}</a>
				{/each}
			</div>
		</div>
	</li>
	{#each branchesAfter(u.id) as t (t.id)}
		<li class="branch" id="t-{t.id}">
			<div class="branch-head">
				<span class="fork">⑂</span>
				<strong>{t.title}</strong>
				<span class="small muted">branch · {percent(subjectCount(s, done, t.id))}% · can start here</span>
			</div>
			<ol class="line">
				{#each groupStages(trackUnits(t.id)) as g, gi (gi)}
					{#if g.stage}<li class="stage small">{g.stage}</li>{/if}
					{#each g.units as bu (bu.id)}{@render unitRow(bu)}{/each}
				{/each}
			</ol>
		</li>
	{/each}
{/snippet}

{#if courses.error}
	<p class="error">{courses.error}</p>
{:else if !courses.list}
	<p class="muted">Loading…</p>
{:else if !s}
	<h1>Course not found</h1>
	<p><a href="/">See all courses</a></p>
{:else}
	<div class="head" style="--h: {s.hue}">
		<span class="icon">{s.icon}</span>
		<div class="title">
			<h1>{s.title}</h1>
			<p class="muted">{s.summary}</p>
		</div>
		<Ring value={percent(count)} hue={s.hue} size={64} />
	</div>

	<div class="actions">
		{#if next}
			<a class="pill go" href="/learn/{s.id}/{next.unit.id}/{next.lesson.id}">{count.done === 0 ? 'Start' : 'Continue'}: {next.lesson.title} →</a>
		{:else}
			<span class="pill done">All {count.total} lessons learned 🎉</span>
		{/if}
		<span class="small muted">{count.done} of {count.total} lessons</span>
		{#if count.done > 0}<button class="quiet small" onclick={reset}>Clear progress</button>{/if}
	</div>

	<nav class="jump" aria-label="Sections">
		{#each groups as g, gi (gi)}
			{#if g.stage}<a class="pill" href="#st-{gi}">{g.stage}</a>{/if}
		{/each}
		{#each s.tracks.slice(1) as t (t.id)}
			<a class="pill" href="#t-{t.id}">⑂ {t.title}</a>
		{/each}
	</nav>

	<ol class="line" style="--h: {s.hue}">
		{#each groups as g, gi (gi)}
			{#if g.stage}<li class="stage" id="st-{gi}">{g.stage}</li>{/if}
			{#each g.units as u (u.id)}{@render unitRow(u)}{/each}
		{/each}
	</ol>
{/if}

<style>
	.head { display: flex; align-items: center; gap: 1rem; }
	.head .title { flex: 1; }
	.head p { margin: 0; }
	.icon {
		display: grid; place-items: center; width: 3.4rem; height: 3.4rem; border-radius: 14px; font-size: 1.8rem; flex: none;
		background: hsl(var(--h) 75% 55% / 0.16); color: hsl(var(--h) 70% 45%);
	}
	.actions { display: flex; align-items: center; gap: 0.75rem; flex-wrap: wrap; margin: 1rem 0; }
	.go { background: var(--accent); color: #fff; font-weight: 600; padding: 0.4rem 0.9rem; }
	.jump { display: flex; flex-wrap: wrap; gap: 0.35rem; margin-bottom: 1.25rem; position: sticky; top: 3.1rem; z-index: 5; padding: 0.4rem 0; background: var(--bg); }
	.line { list-style: none; margin: 0; padding: 0 0 0 1.1rem; border-left: 3px solid hsl(var(--h, 220) 60% 55% / 0.35); }
	.stage { font-weight: 700; color: var(--muted); text-transform: uppercase; letter-spacing: 0.06em; font-size: 0.8rem; margin: 1.2rem 0 0.4rem -1.1rem; padding-left: 1.6rem; scroll-margin-top: 6.5rem; }
	.unit { position: relative; display: flex; gap: 0.75rem; padding: 0.55rem 0; scroll-margin-top: 7rem; }
	.node {
		position: absolute; left: -2.05rem; top: 0.6rem; width: 1.6rem; height: 1.6rem; border-radius: 50%;
		background: radial-gradient(var(--bg) 52%, transparent 54%), conic-gradient(hsl(var(--h, 220) 70% 52%) calc(var(--p) * 1%), var(--panel-2) 0);
		display: grid; place-items: center; font-size: 0.8rem; font-weight: 700; color: #fff;
	}
	.node.full { background: hsl(var(--h, 220) 70% 50%); }
	.body { margin-left: 0.6rem; min-width: 0; }
	.row { display: flex; gap: 0.6rem; align-items: baseline; }
	.utitle { font-weight: 650; font-size: 1.05rem; color: var(--text); }
	.lessons { display: flex; flex-wrap: wrap; gap: 0.3rem; margin-top: 0.35rem; }
	.branch { margin: 0.4rem 0 0.8rem 0.6rem; padding: 0.6rem 0.8rem 0.4rem 1rem; background: var(--panel); border: 1px dashed var(--line); border-radius: var(--radius); scroll-margin-top: 7rem; }
	.branch-head { display: flex; gap: 0.5rem; align-items: baseline; flex-wrap: wrap; margin-bottom: 0.3rem; }
	.fork { color: hsl(var(--h, 220) 70% 50%); font-size: 1.1rem; }
	.branch .stage { margin-top: 0.6rem; }
</style>
