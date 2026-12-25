<!-- Three balls, the same two keys, different easing. -->
<script>
	import Choice from './Choice.svelte';
	import { frames } from './frame.js';
	import { ease } from './shape.js';
	let kind = $state('Cubic'), now = $state(0);
	const SIDES = [['in', 'Ease in: gentle start'], ['out', 'Ease out: gentle stop'], ['in-out', 'Ease in and out']];
	let t = $derived(Math.min(1, now));
	const curve = (/** @type {string} */ side) => Array.from({ length: 61 }, (_, i) => `${470 + i * 1.6},${50 - ease(kind, side, i / 60) * 36}`).join(' ');
</script>

<div class="viz-body" use:frames={(dt) => (now = (now + dt / 1.8) % 1.35)}>
	<svg class="viz-svg" viewBox="0 0 600 216" role="img" aria-label="Easing compared">
		{#each SIDES as [side, name], r (side)}
			<g transform="translate(0 {r * 70})">
				<text class="svg-muted" x="20" y="14">{name}</text><line x1="30" y1="42" x2="430" y2="42" stroke="var(--line)" stroke-width="3" />
				{#each Array.from({ length: 13 }, (_, i) => i / 12) as g (g)}<circle cx={30 + 400 * ease(kind, side, g)} cy="42" r="4" fill="var(--c2)" opacity="0.4" />{/each}
				<circle cx={30 + 400 * ease(kind, side, t)} cy="42" r="12" fill="var(--c2)" /><polyline points={curve(side)} fill="none" stroke="var(--accent)" stroke-width="2.5" />
			</g>
		{/each}
	</svg>
	<div class="viz-controls"><Choice options={['Constant', 'Linear', 'Sinusoidal', 'Quadratic', 'Cubic', 'Quintic', 'Exponential', 'Circular', 'Back', 'Elastic', 'Bounce']} bind:value={kind} /></div>
</div>
