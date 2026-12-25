<!-- Timing, spacing, squash and arcs in one bouncing ball. -->
<script>
	import Slider from './Slider.svelte';
	import { frames } from './frame.js';
	let squash = $state(0.35), bounce = $state(0.75), even = $state(false), ghosts = $state(true), now = $state(0);
	const T = 3.2;
	/** Where the ball is after T seconds. @param {number} t */
	const ball = (t) => {
		let h = 1, half = 0.5, start = -half;
		for (let i = 0; i < 9; i++) {
			const u = (t - start) / (2 * half);
			if (u < 1) { const v = even ? 1 - Math.abs(2 * u - 1) : 1 - (2 * u - 1) ** 2; return { y: h * v, speed: even ? 0.5 : Math.abs(2 * u - 1) * Math.sqrt(h), near: Math.min(u, 1 - u) * half * 2 }; }
			start += 2 * half; h *= bounce ** 1.6; half *= bounce ** 0.8;
		}
		return { y: 0, speed: 0, near: 1 };
	};
	/** @param {number} t */
	const draw = (t) => {
		const b = ball(t), hit = Math.max(0, 1 - b.near / 0.05) * (b.speed > 0.05 ? 1 : 0), long = b.speed * squash * 0.45 * (1 - hit), k = hit * squash * Math.min(1, b.speed + 0.2);
		const sy = 1 + long - k, r = 17;
		return { x: 40 + (t / T) * 520, y: 196 - b.y * 155 - r * sy, sx: 1 / Math.sqrt(sy), sy };
	};
	let b = $derived(draw(Math.min(T, now)));
	const marks = Array.from({ length: 39 }, (_, i) => i / 12);
</script>

<div class="viz-body" use:frames={(dt) => (now = (now + dt) % (T + 0.5))}>
	<svg class="viz-svg" viewBox="0 0 600 216" role="img" aria-label="A bouncing ball">
		<line x1="20" y1="197" x2="580" y2="197" stroke="var(--axis)" stroke-width="2" />
		{#if ghosts}{#each marks as t (t)}{@const g = draw(t)}<ellipse cx={g.x} cy={g.y} rx={17 * g.sx} ry={17 * g.sy} fill="none" stroke="var(--c1)" opacity="0.4" />{/each}{/if}
		<ellipse cx={b.x} cy={b.y} rx={17 * b.sx} ry={17 * b.sy} fill="var(--c2)" />
	</svg>
	<div class="viz-controls">
		<Slider label="Squash and stretch" min={0} max={0.9} bind:value={squash} digits={2} />
		<Slider label="Bounciness" min={0.4} max={0.92} bind:value={bounce} digits={2} />
		<label><span><input type="checkbox" bind:checked={even} /> Even spacing (wrong)</span></label>
		<label><span><input type="checkbox" bind:checked={ghosts} /> Show each frame</span></label>
	</div>
</div>
