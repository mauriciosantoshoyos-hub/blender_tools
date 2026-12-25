<!-- Green screen: turn "how green is this pixel" into a matte, then clean it up. -->
<script>
	import Slider from './Slider.svelte';
	import Choice from './Choice.svelte';
	import { paint, dice } from './frame.js';
	import { perlin } from './shape.js';
	let black = $state(0), white = $state(1), spill = $state(0), see = $state('Shot');
	/** @type {HTMLCanvasElement | undefined} */
	let canvas = $state();
	const W = 360, H = 190;
	const grain = (() => { const r = dice(4); return Float32Array.from({ length: W * H }, () => (r() - 0.5) * 0.05); })();
	/** The person: how much of the pixel they cover, and their color. @param {number} x @param {number} y @returns {[number, number[]]} */
	const person = (x, y) => {
		const hx = x - 180, hy = y - 72, a = Math.atan2(hy, hx), hair = 38 + (hy < 10 ? 13 + 9 * perlin(a * 9, 2) + 5 * Math.sin(a * 40) : 0);
		const head = Math.hypot(hx / 0.86, hy), body = Math.hypot(hx / 1.5, y - 195) - 62;
		if (head < 33 && hy > -16) return [1, [0.93, 0.72, 0.58]];
		if (head < hair) return [Math.min(1, (hair - head) / 9), [0.42, 0.25, 0.14]];
		if (body < 0) return [Math.min(1, -body / 2), [0.25, 0.36, 0.72]];
		return [0, [0, 0, 0]];
	};
	$effect(() => {
		const lo = black, hi = white, s = spill, view = see;
		paint(canvas, (x, y) => {
			const [cover, col] = person(x, y), g = grain[y * W + x], fold = perlin(x / 60, y / 90) * 0.09;
			const screen = [0.13 + fold * 0.4, 0.72 + fold, 0.24 + fold * 0.4];
			const near = Math.min(1, cover + 0) , bounce = 0.13;
			const shot = col.map((c, i) => c * near * (i === 1 ? 1 + bounce * 1.2 : 1) + screen[i] * (1 - near) + g);
			if (view === 'Shot') return shot;
			const green = shot[1] - Math.max(shot[0], shot[2]), raw = 1 - Math.max(0, green) / 0.48;
			const matte = Math.min(1, Math.max(0, (raw - lo) / Math.max(0.01, hi - lo)));
			if (view === 'Matte') return [matte, matte, matte];
			const limit = Math.min(shot[1], (shot[0] + shot[2]) / 2 + 0.03), clean = [shot[0], shot[1] + (limit - shot[1]) * s, shot[2]];
			const sky = [0.98 - y * 0.002, 0.62 - y * 0.0006, 0.5 + y * 0.001];
			return clean.map((c, i) => c * matte + sky[i] * (1 - matte));
		});
	});
</script>

<div class="viz-body">
	<canvas bind:this={canvas} width={W} height={H} aria-label={see}></canvas>
	<div class="viz-controls"><Choice options={['Shot', 'Matte', 'Result']} bind:value={see} /><Slider label="Black level" min={0} max={0.8} bind:value={black} digits={2} /><Slider label="White level" min={0.2} max={1} bind:value={white} digits={2} /><Slider label="Despill" min={0} max={1} bind:value={spill} digits={2} /></div>
</div>

<style>canvas { width: 100%; border-radius: 8px; display: block; }</style>
