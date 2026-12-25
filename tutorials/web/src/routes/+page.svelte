<!-- Home: the whole craft on one map, paths to a goal, and every course. -->
<script>
	import Ring from '#lib/Ring.svelte';
	import RouteMap from '#lib/visuals/RouteMap.svelte';
	import { figure } from '#lib/figure.js';
	import { courses, loadCourses, findSubject } from '#lib/courses.svelte.js';
	import { progress } from '#lib/progress.svelte.js';
	import { subjectCount, percent, nextLesson } from '#lib/progress.js';
	import { COVERS, GROUPS, PATHS, pathSteps } from '#lib/paths.js';

	loadCourses();
	let done = $derived(progress.value.done);
	let totals = $derived(
		(courses.list ?? []).map((s) => subjectCount(s, done)).reduce((a, b) => ({ done: a.done + b.done, total: a.total + b.total }), { done: 0, total: 0 })
	);
	let resume = $derived.by(() => {
		const [sid] = progress.value.last.split('/');
		const s = sid ? findSubject(sid) : null;
		const n = s ? nextLesson(s, done) : null;
		return s && n ? { s, n } : null;
	});
	let paths = $derived(PATHS.map((p) => { const steps = courses.list ? pathSteps(p, courses.list) : []; return { p, total: steps.length, done: steps.filter((s) => s.key in done).length }; }));
</script>

<div class="hero">
	<div class="words">
		<h1>Learn how Blender thinks</h1>
		<p>Every part of Blender, from the idea up. Play with the pictures, then find the buttons.</p>
		<div class="go">
			<a class="pill big" href="/paths/first-week">Start from zero →</a>
			<a class="pill" href="/everything">Look something up</a>
		</div>
		{#if courses.list}
			<div class="small muted">{totals.done} of {totals.total} lessons learned. Your progress stays in this browser.</div>
			<div class="bar" style="max-width: 18rem"><span style="width: {percent(totals)}%"></span></div>
		{/if}
	</div>
	<img src={figure('hero-studio')} alt="Balls of clay, glass and gold in a small studio, made in Blender" width="720" height="450" />
</div>

{#if resume}
	<a class="card resume" href="/learn/{resume.s.id}/{resume.n.unit.id}/{resume.n.lesson.id}" style="--h: {resume.s.hue}">
		<span class="icon">{resume.s.icon}</span>
		<span><span class="small muted">Pick up where you left off · {resume.s.title}</span><br /><strong>{resume.n.lesson.title}</strong> <span class="muted">in {resume.n.unit.title}</span></span>
		<span class="cont">Continue →</span>
	</a>
{/if}

<section>
	<h2>The whole craft on one map</h2>
	<p class="muted">Everything made in Blender travels some of this road. Click a stop to see what happens there.</p>
	<div class="card map"><RouteMap /></div>
</section>

<section>
	<h2>What do you want to make?</h2>
	<p class="muted">A path picks the lessons you need from several courses, in order.</p>
	<div class="grid">
		{#each paths as { p, total, done: d } (p.id)}
			<a class="card tile" href="/paths/{p.id}">
				<img src={figure(p.picture)} alt="" loading="lazy" width="720" height="450" />
				<strong>{p.icon} {p.title}</strong>
				<span class="small muted">{p.says}</span>
				<span class="small foot">{d}/{total || p.lessons.length} lessons</span>
			</a>
		{/each}
	</div>
</section>

{#if courses.error}
	<p class="error">{courses.error} <button onclick={() => loadCourses(true)}>Try again</button></p>
{:else if !courses.list}
	<p class="muted">Loading courses…</p>
{:else}
	{#each GROUPS as g (g.title)}
		<section>
			<h2>{g.title}</h2>
			<p class="muted">{g.says}</p>
			<div class="grid">
				{#each g.ids.map(findSubject).filter((s) => s !== null) as s (s.id)}
					{@const c = subjectCount(s, done)}
					<a class="card tile course" href="/learn/{s.id}" style="--h: {s.hue}">
						<img src={figure(COVERS[s.id])} alt="" loading="lazy" width="720" height="450" />
						<span class="top"><strong>{s.icon} {s.title}</strong><Ring value={percent(c)} hue={s.hue} size={38} /></span>
						<span class="small muted">{s.summary}</span>
						<span class="small foot">{s.units.length} units · {c.done}/{c.total} lessons</span>
					</a>
				{/each}
			</div>
		</section>
	{/each}
{/if}

<style>
	.hero { display: grid; grid-template-columns: 1fr 1.05fr; gap: 1.5rem; align-items: center; margin-bottom: 1.5rem; }
	.hero h1 { font-size: 2.3rem; line-height: 1.1; margin: 0 0 0.5rem; }
	.hero p { font-size: 1.1rem; margin: 0 0 1rem; }
	.hero img { width: 100%; height: auto; border-radius: 18px; display: block; }
	.words { display: grid; gap: 0.45rem; }
	.words p, .words h1 { margin-bottom: 0; }
	.go { display: flex; gap: 0.5rem; flex-wrap: wrap; margin: 0.5rem 0; }
	.big { background: var(--accent); color: #fff; font-weight: 700; padding: 0.55rem 1.1rem; font-size: 1.05rem; }
	section { margin-top: 2rem; }
	.map :global(.viz-body) { max-width: 46rem; margin: 0 auto; }
	section h2 { margin: 0; }
	section > p { margin: 0.1rem 0 0.8rem; }
	.icon { display: inline-grid; place-items: center; width: 2.6rem; height: 2.6rem; border-radius: 12px; font-size: 1.35rem; background: hsl(var(--h) 75% 55% / 0.16); }
	.resume { display: flex; align-items: center; gap: 0.9rem; color: var(--text); border-left: 5px solid hsl(var(--h) 70% 52%); }
	.resume .cont { margin-left: auto; color: var(--accent); font-weight: 600; white-space: nowrap; }
	.tile { color: var(--text); display: flex; flex-direction: column; gap: 0.3rem; padding: 0 0 0.8rem; overflow: hidden; transition: transform 0.15s; }
	.tile > :not(img) { margin: 0 0.9rem; }
	.tile img { width: 100%; height: auto; display: block; margin-bottom: 0.35rem; background: var(--panel-2); }
	.tile:hover, .resume:hover { text-decoration: none; border-color: var(--accent); }
	.tile:hover { transform: translateY(-2px); }
	.course { border-bottom: 4px solid hsl(var(--h) 70% 52%); }
	.top { display: flex; justify-content: space-between; align-items: center; gap: 0.5rem; min-height: 38px; }
	.foot { margin-top: auto !important; padding-top: 0.3rem; color: var(--muted); }
	@media (max-width: 46rem) { .hero { grid-template-columns: 1fr; } .hero img { order: -1; } .hero h1 { font-size: 1.8rem; } }
	@media (prefers-reduced-motion: reduce) { .tile, .tile:hover { transition: none; transform: none; } }
</style>
