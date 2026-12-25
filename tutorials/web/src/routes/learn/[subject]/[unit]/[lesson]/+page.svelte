<!-- One lesson: the explanation and visuals, a quiz that answers at once,
     and a "learned" mark that fills the course map. -->
<script>
	import { page } from '$app/state';
	import { api } from '#lib/api.js';
	import Blocks from '#lib/Blocks.svelte';
	import Quiz from '#lib/Quiz.svelte';
	import { courses, loadCourses, findSubject } from '#lib/courses.svelte.js';
	import { progress, markDone, markOpened } from '#lib/progress.svelte.js';
	import { lessonKey, unitCount } from '#lib/progress.js';
	import { title } from '#lib/app.js';
	import { PATHS, pathSteps, stepAfter } from '#lib/paths.js';

	loadCourses();
	/** @type {any} */
	let lesson = $state(null);
	let error = $state('');
	let p = $derived(page.params);
	let key = $derived(lessonKey(p.subject ?? '', p.unit ?? '', p.lesson ?? ''));
	let learned = $derived(key in progress.value.done);
	let subject = $derived(courses.list ? findSubject(p.subject ?? '') : null);
	let unit = $derived(subject?.units.find((u) => u.id === p.unit) ?? null);

	// Reached from a path (?path=...): the way on is the path's next lesson, not the course's.
	let path = $derived(PATHS.find((x) => x.id === page.url.searchParams.get('path')));
	let onward = $derived(path && courses.list ? stepAfter(pathSteps(path, courses.list), key) : null);

	$effect(() => {
		const path = `/api/lessons/${p.subject}/${p.unit}/${p.lesson}`;
		error = '';
		api('GET', path)
			.then((l) => {
				lesson = l;
				markOpened(lessonKey(l.subject, l.unit, l.id));
				window.scrollTo(0, 0);
			})
			.catch((e) => {
				lesson = null;
				error = e.message;
			});
	});
</script>

<svelte:head><title>{lesson ? `${lesson.title} · ${title}` : title}</title></svelte:head>

<div class="narrow" style="--h: {subject?.hue ?? 220}">
	<div class="crumbs small">
		{#if path}<a href="/paths/{path.id}">{path.icon} {path.title}</a><span class="muted">·</span>{/if}
		<a href="/learn/{p.subject}">{subject?.icon ?? ''} {lesson?.subject_title ?? subject?.title ?? 'Course'}</a>
		<span class="muted">›</span>
		<a href="/learn/{p.subject}#u-{p.unit}">{lesson?.unit_title ?? unit?.title ?? ''}</a>
	</div>

	{#if error}
		<h1>Lesson not found</h1>
		<p class="error">{error}</p>
		<p><a href="/learn/{p.subject}">Back to the course map</a></p>
	{:else if !lesson}
		<p class="muted">Loading…</p>
	{:else}
		{#if unit && unit.lessons.length > 1}
			<div class="dots" aria-label="Lessons in this unit">
				{#each unit.lessons as l, i (l.id)}
					<a
						href="/learn/{p.subject}/{p.unit}/{l.id}"
						class:here={l.id === lesson.id}
						class:done={lessonKey(p.subject ?? '', unit.id, l.id) in progress.value.done}
						title={l.title}>{i + 1}</a
					>
				{/each}
				<span class="small muted">{unitCount(p.subject ?? '', unit, progress.value.done).done}/{unit.lessons.length} learned</span>
			</div>
		{/if}
		<h1>{lesson.title}</h1>
		<article class="lesson">
			<Blocks blocks={lesson.blocks} />
		</article>

		{#key key}
			<Quiz questions={lesson.quiz} onperfect={() => markDone(key, true)} />
		{/key}

		<div class="footer">
			<button class:primary={!learned} onclick={() => markDone(key, !learned)}>
				{learned ? '✓ Learned (undo)' : 'Mark as learned'}
			</button>
			<span class="spacer"></span>
			{#if lesson.prev}<a class="pill" href="/learn/{lesson.prev.subject}/{lesson.prev.unit}/{lesson.prev.lesson}">← {lesson.prev.title}</a>{/if}
			{#if path && onward}<a class="pill next" href="/learn/{onward.key}?path={path.id}">{onward.title} →</a>
			{:else if path}<a class="pill next" href="/paths/{path.id}">Back to the path</a>
			{:else if lesson.next}<a class="pill next" href="/learn/{lesson.next.subject}/{lesson.next.unit}/{lesson.next.lesson}">{lesson.next.title} →</a>
			{:else}<a class="pill" href="/learn/{p.subject}">Back to the map</a>{/if}
		</div>
	{/if}
</div>

<style>
	.narrow { max-width: 50rem; margin: 0 auto; }
	.crumbs { display: flex; gap: 0.4rem; margin-bottom: 0.6rem; }
	.dots { display: flex; gap: 0.3rem; align-items: center; margin-bottom: 0.6rem; }
	.dots a {
		width: 1.7rem; height: 1.7rem; border-radius: 50%; display: grid; place-items: center; font-size: 0.8rem;
		background: var(--panel-2); color: var(--muted); border: 2px solid transparent;
	}
	.dots a.done { background: hsl(var(--h) 70% 52%); color: #fff; }
	.dots a.here { border-color: hsl(var(--h) 70% 45%); color: var(--text); font-weight: 700; }
	.dots a:hover { text-decoration: none; }
	.footer { display: flex; gap: 0.5rem; align-items: center; flex-wrap: wrap; margin-top: 1.25rem; padding-top: 1rem; border-top: 1px solid var(--line); }
	.spacer { flex: 1; }
	.next { background: var(--accent); color: #fff; }
	.dots a.done.here { color: #fff; }
</style>
