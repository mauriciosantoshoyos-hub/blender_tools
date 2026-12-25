<!-- Unwrapping: cut along seams, then lay the surface flat. -->
<script>
	import Stage3D from './Stage3D.svelte';
	import Slider from './Slider.svelte';
	import { add, turn } from './solid.js';
	/** @typedef {import('./solid.js').V3} V3 */
	let open = $state(0.35);
	const HUES = ['#e07a3f', '#4f86e0', '#4fae72', '#b06ad0', '#d0a53a', '#d6457f'];
	/** Fold a cross of six squares into a cube: each square hinges on the one it is joined to. */
	let faces = $derived.by(() => {
		const a = 90 * (1 - open);
		const sq = /** @type {V3[]} */ ([[0, 0, 0], [1, 0, 0], [1, 1, 0], [0, 1, 0]]);
		/** @type {(p: V3) => V3} */ const right = (p) => add(turn(p, 'y', -a), [1, 0, 0]);
		/** @type {(p: V3) => V3} */ const left = (p) => turn(add(p, [-1, 0, 0]), 'y', a);
		/** @type {(p: V3) => V3} */ const up = (p) => add(turn(p, 'x', a), [0, 1, 0]);
		/** @type {(p: V3) => V3} */ const down = (p) => turn(add(p, [0, -1, 0]), 'x', -a);
		const all = [sq, sq.map(right), sq.map(left), sq.map(up), sq.map(down), sq.map((p) => up(up(p)))];
		return all.flatMap((q, k) => {
			// A checker on every face shows that nothing stretches.
			const out = [];
			const at = (/** @type {number} */ u, /** @type {number} */ v) => /** @type {V3} */ ([0, 1, 2].map((i) => q[0][i] + (q[1][i] - q[0][i]) * u + (q[3][i] - q[0][i]) * v));
			for (let i = 0; i < 4; i++) for (let j = 0; j < 4; j++) out.push({ p: [at(i / 4, j / 4), at((i + 1) / 4, j / 4), at((i + 1) / 4, (j + 1) / 4), at(i / 4, (j + 1) / 4)], color: (i + j) % 2 ? HUES[k] : '#f1f3f7', stroke: 'none' });
			return out;
		});
	});
</script>

<div class="viz-body">
	<Stage3D {faces} zoom={92} target={[0.5, 0.7, 0.35]} pitch={48} yaw={22} />
	<div class="viz-controls"><Slider label="Unwrap" min={0} max={1} bind:value={open} format={(v) => `${Math.round(v * 100)}%`} /></div>
</div>
