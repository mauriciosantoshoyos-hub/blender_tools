<!-- A lesson's quiz: answers show right or wrong at once with the reason.
     Nothing is recorded; Reset clears it. Getting every question right calls
     onperfect (the lesson page marks the lesson learned). -->
<script>
	import Inline from './Inline.svelte';
	/** @type {{ questions: { q: string, choices: string[], answer: number, why: string }[], onperfect?: () => void }} */
	let { questions, onperfect } = $props();
	/** @type {(number | null)[]} */
	let picked = $state([]);
	$effect.pre(() => {
		picked = questions.map(() => null);
	});
	let answered = $derived(picked.filter((p) => p !== null).length);
	let right = $derived(picked.filter((p, i) => p !== null && p === questions[i]?.answer).length);
	let allRight = $derived(questions.length > 0 && right === questions.length);
	let told = $state(false);

	/** @param {number} qi @param {number} ci */
	function pick(qi, ci) {
		if (picked[qi] !== null) return;
		picked = picked.map((p, i) => (i === qi ? ci : p));
	}
	$effect(() => {
		if (allRight && !told) {
			told = true;
			onperfect?.();
		}
	});
	function reset() {
		picked = questions.map(() => null);
		told = false;
	}
</script>

<section class="quiz card" aria-label="Quiz">
	<div class="quiz-head">
		<h2 style="margin: 0">Check yourself</h2>
		<span class="chip"><b>score</b> {right} / {questions.length}</span>
		{#if answered > 0}<button class="quiet small" onclick={reset}>Reset</button>{/if}
	</div>
	{#each questions as q, qi (qi)}
		<div class="question">
			<div class="q">{qi + 1}. <Inline text={q.q} /></div>
			<div class="choices">
				{#each q.choices as c, ci (ci)}
					{@const done = picked[qi] !== null && picked[qi] !== undefined}
					<button
						class="choice"
						class:right={done && ci === q.answer}
						class:wrong={done && ci === picked[qi] && ci !== q.answer}
						aria-pressed={picked[qi] === ci}
						disabled={done && ci !== q.answer && ci !== picked[qi]}
						onclick={() => pick(qi, ci)}
					>
						{#if done && ci === q.answer}✓ {:else if done && ci === picked[qi]}✗ {/if}<Inline text={c} />
					</button>
				{/each}
			</div>
			{#if picked[qi] !== null && picked[qi] !== undefined}
				<div class="why" role="status">
					{picked[qi] === q.answer ? 'Right.' : 'Not quite.'} <Inline text={q.why} />
				</div>
			{/if}
		</div>
	{/each}
	{#if allRight}<p class="small" style="color: var(--ok); margin: 0">All right! Lesson marked as learned.</p>{/if}
</section>
