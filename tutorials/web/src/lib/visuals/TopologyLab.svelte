<!-- Edge loops: click an edge and see how far a loop runs, and what stops it. -->
<script>
	import Choice from './Choice.svelte';
	let flow = $state('Clean grid');
	const N = 6, S = 56, X0 = 132, Y0 = 20;
	/** Each cell is a quad; some are cut into triangles, which stop loops. */
	let cut = $derived(flow === 'Clean grid' ? new Set() : flow === 'Two triangles' ? new Set(['3,2']) : new Set(['1,1', '3,2', '4,4', '2,4']));
	let pick = $state({ dir: 'v', i: 3, j: 0 });
	let loop = $derived.by(() => {
		// A vertical edge loop runs along a column line; it needs four edges meeting at each point.
		const got = [];
		const bad = (/** @type {number} */ x, /** @type {number} */ y) => [[x - 1, y - 1], [x, y - 1], [x - 1, y], [x, y]].some(([a, b]) => cut.has(`${a},${b}`));
		for (const step of [-1, 1]) {
			let k = pick.dir === 'v' ? pick.j : pick.i;
			if (step === 1) got.push(k);
			for (;;) {
				const corner = step === 1 ? k + 1 : k;
				const [x, y] = pick.dir === 'v' ? [pick.i, corner] : [corner, pick.j];
				if (corner <= 0 || corner >= N || bad(x, y)) break;
				k += step;
				got.push(k);
			}
		}
		return got;
	});
	const isOn = (/** @type {string} */ dir, /** @type {number} */ i, /** @type {number} */ j) => dir === pick.dir && (dir === 'v' ? i === pick.i && loop.includes(j) : j === pick.j && loop.includes(i));
	const R = Array.from({ length: N + 1 }, (_, i) => i), C = R.slice(0, N);
</script>

<div class="viz-body">
	<div class="viz-controls"><Choice options={['Clean grid', 'Two triangles', 'Messy']} bind:value={flow} /><span class="chip"><b>Loop length</b> {loop.length} of {N} edges</span></div>
	<svg class="viz-svg" viewBox="0 0 600 376" role="group" aria-label="A mesh to pick edges on">
		{#each C as j (j)}{#each C as i (i)}
			<rect x={X0 + i * S} y={Y0 + j * S} width={S} height={S} fill={cut.has(`${i},${j}`) ? 'color-mix(in srgb, var(--c2) 35%, var(--panel-2))' : 'var(--panel-2)'} />
			{#if cut.has(`${i},${j}`)}<line x1={X0 + i * S} y1={Y0 + j * S} x2={X0 + (i + 1) * S} y2={Y0 + (j + 1) * S} stroke="var(--c2)" stroke-width="2" />{/if}
		{/each}{/each}
		{#each R as a (a)}{#each C as b (b)}
			{#each [{ d: 'v', i: a, j: b, x1: X0 + a * S, y1: Y0 + b * S, x2: X0 + a * S, y2: Y0 + (b + 1) * S }, { d: 'h', i: b, j: a, x1: X0 + b * S, y1: Y0 + a * S, x2: X0 + (b + 1) * S, y2: Y0 + a * S }] as e (e.d)}
				<line x1={e.x1} y1={e.y1} x2={e.x2} y2={e.y2} stroke={isOn(e.d, e.i, e.j) ? 'var(--c5)' : 'var(--axis)'} stroke-width={isOn(e.d, e.i, e.j) ? 6 : 1.6} stroke-linecap="round" />
				<line x1={e.x1} y1={e.y1} x2={e.x2} y2={e.y2} stroke="transparent" stroke-width="16" style="cursor: pointer" role="button" tabindex="-1" aria-label="Edge" onclick={() => (pick = { dir: e.d, i: e.i, j: e.j })} onkeydown={() => {}} />
			{/each}
		{/each}{/each}
	</svg>
</div>
