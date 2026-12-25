<!-- Blend modes: arithmetic on two pictures. -->
<script>
	import Slider from './Slider.svelte';
	import Choice from './Choice.svelte';
	import { paint } from './frame.js';
	import { blend, layered } from './shape.js';
	let mode = $state('Multiply'), factor = $state(1);
	/** @type {(HTMLCanvasElement | undefined)[]} */
	let c = $state([undefined, undefined, undefined]);
	const A = (/** @type {number} */ u, /** @type {number} */ v) => { const b = Math.floor(u * 6) % 2 ? 0.08 : 0; return [0.85 - v * 0.5 - b, 0.55 - v * 0.2 - b, 0.3 + v * 0.3 - b]; };
	const B = (/** @type {number} */ u, /** @type {number} */ v) => { const n = Math.min(1, Math.max(0, (layered(u * 4, v * 4, 3, 0.6) - 0.3) * 2.4)); return [n, n, n]; };
	const RULE = /** @type {Record<string, string>} */ ({ Mix: 'B replaces A', Multiply: 'A × B: white does nothing, black turns black', Screen: 'the opposite of multiply: black does nothing', Overlay: 'multiplies the darks, screens the lights: more contrast', Add: 'A + B: light on light', Subtract: 'A − B', Difference: 'how far apart they are: black means the same', Darken: 'the darker of the two', Lighten: 'the lighter of the two', Divide: 'A ÷ B' });
	$effect(() => {
		const m = mode, f = factor;
		paint(c[0], (x, y, w, h) => A(x / w, y / h));
		paint(c[1], (x, y, w, h) => B(x / w, y / h));
		paint(c[2], (x, y, w, h) => { const a = A(x / w, y / h), b = B(x / w, y / h); return a.map((v, i) => Math.min(1, Math.max(0, v + (blend(m, v, b[i]) - v) * f))); });
	});
</script>

<div class="viz-body">
	<div class="three">
		{#each ['A, underneath', 'B, on top', `Result: ${mode}`] as name, i (i)}<div><canvas bind:this={c[i]} width="180" height="140"></canvas><div class="small muted">{name}</div></div>{/each}
	</div>
	<div class="viz-controls"><Choice options={Object.keys(RULE)} bind:value={mode} /><Slider label="Factor" min={0} max={1} bind:value={factor} digits={2} /></div>
	<p class="small" style="margin: 0">{mode}: {RULE[mode]}.</p>
</div>

<style>
	.three { display: grid; grid-template-columns: repeat(3, 1fr); gap: 0.6rem; text-align: center; }
	canvas { width: 100%; border-radius: 8px; display: block; }
</style>
