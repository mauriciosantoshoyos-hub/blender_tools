<!-- Mixing light must happen in linear numbers, not in screen numbers. -->
<script>
	import Slider from './Slider.svelte';
	import { toLinear, toSrgb } from './shape.js';
	let mix = $state(0.5);
	const PAIRS = [[[1, 0.1, 0.1], [0.1, 0.9, 0.2]], [[1, 0.85, 0.1], [0.1, 0.25, 1]], [[1, 1, 1], [0, 0, 0]]];
	const css = (/** @type {number[]} */ c) => `rgb(${c.map((v) => Math.round(v * 255)).join(' ')})`;
	const wrong = (/** @type {number[]} */ a, /** @type {number[]} */ b, /** @type {number} */ t) => a.map((v, i) => v + (b[i] - v) * t);
	const right = (/** @type {number[]} */ a, /** @type {number[]} */ b, /** @type {number} */ t) => a.map((v, i) => toSrgb(toLinear(v) + (toLinear(b[i]) - toLinear(v)) * t));
	const steps = Array.from({ length: 60 }, (_, i) => i / 59);
</script>

<div class="viz-body">
	<svg class="viz-svg" viewBox="0 0 600 226" role="img" aria-label="Colors mixed two ways">
		{#each PAIRS as [a, b], r (r)}
			{#each steps as t, i (i)}<rect x={100 + i * 7} y={12 + r * 72} width="7.5" height="26" fill={css(wrong(a, b, t))} /><rect x={100 + i * 7} y={40 + r * 72} width="7.5" height="26" fill={css(right(a, b, t))} />{/each}
			<text class="svg-muted" x="92" y={29 + r * 72} text-anchor="end">screen numbers</text><text x="92" y={57 + r * 72} text-anchor="end" font-size="11.5" font-weight="700">real light</text>
			<rect x="534" y={12 + r * 72} width="26" height="26" fill={css(wrong(a, b, mix))} /><rect x="534" y={40 + r * 72} width="26" height="26" fill={css(right(a, b, mix))} />
		{/each}
		<line x1={100 + mix * 420} y1="6" x2={100 + mix * 420} y2="214" stroke="var(--text)" stroke-width="2" />
	</svg>
	<div class="viz-controls"><Slider label="Mix" min={0} max={1} bind:value={mix} digits={2} /></div>
</div>
