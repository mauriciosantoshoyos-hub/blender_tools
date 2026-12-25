<!-- Ask a question; the server finds the matching lessons and asks the
     configured model to answer from them, with links to the lessons used. -->
<script>
	import { api } from '#lib/api.js';
	import Inline from '#lib/Inline.svelte';
	import { session } from '#lib/session.svelte.js';

	let question = $state('');
	let busy = $state(false);
	let error = $state('');
	/** @type {{ answer: string, sources: any[] } | null} */
	let result = $state(null);

	async function ask(/** @type {SubmitEvent} */ e) {
		e.preventDefault();
		if (!question.trim()) return;
		busy = true;
		error = '';
		try {
			result = await api('POST', '/api/ask', { question: question.trim() });
		} catch (err) {
			error = /** @type {Error} */ (err).message;
		} finally {
			busy = false;
		}
	}
	let paragraphs = $derived(result ? result.answer.split(/\n{2,}/).map((s) => s.trim()).filter(Boolean) : []);
</script>

<div style="max-width: 46rem; margin: 0 auto">
	<h1>Ask</h1>
	{#if session.user === null}
		<p>Ask answers questions from the lessons using an AI model. Sign in to use it, since it uses your API key.</p>
		<p><a href="/login">Sign in</a> · or <a href="/search">search the lessons</a> without signing in.</p>
	{:else}
		<p class="muted">Answers come only from these lessons, with links to them.</p>
		<form class="askform" onsubmit={ask}>
			<textarea rows="3" placeholder="e.g. Why does a capacitor block DC?" bind:value={question} aria-label="Your question"></textarea>
			<button class="primary" disabled={busy || !question.trim()}>{busy ? 'Thinking…' : 'Ask'}</button>
		</form>
		{#if error}<p class="error">{error}{#if session.user?.is_admin && error.includes('Settings')} <a href="/settings">Open Settings</a>{/if}</p>{/if}
		{#if result}
			<div class="card answer">
				{#each paragraphs as para, i (i)}<p><Inline text={para} /></p>{/each}
				{#if result.sources.length}
					<div class="small muted">From the lessons:</div>
					<ol class="sources">
						{#each result.sources as src (src.n)}
							<li value={src.n}><a href="/learn/{src.subject}/{src.unit}/{src.lesson}">{src.title}</a></li>
						{/each}
					</ol>
				{/if}
			</div>
		{/if}
	{/if}
</div>

<style>
	.askform { max-width: none; }
	.askform button { justify-self: start; }
	.answer { margin-top: 1rem; }
	.sources { margin: 0.3rem 0 0; padding-left: 1.4rem; }
</style>
