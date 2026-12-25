<!-- Filters: each pixel becomes a mix of its neighbours. -->
<script>
	import Slider from './Slider.svelte';
	import Choice from './Choice.svelte';
	import { paint } from './frame.js';
	let kind = $state('Blur'), size = $state(4);
	/** @type {HTMLCanvasElement | undefined} */
	let canvas = $state();
	const W = 260, H = 130;
	/** Lamps over a street, with values above 1 where a lamp is. */
	const base = Float32Array.from({ length: W * H }, (_, i) => {
		const x = i % W, y = Math.floor(i / W);
		for (const [a, b, r] of [[60, 34, 5], [130, 28, 8], [204, 40, 4]]) if (Math.hypot(x - a, y - b) < r) return 4;
		if (y > 92) return 0.2 + ((x + y * 2) % 26 < 3 ? 0.16 : 0);
		return (x > 28 && x < 92 && y > 52) || (x > 158 && x < 240 && y > 60) ? ((x % 14 < 7 && y % 15 < 8) ? 0.55 : 0.24) : 0.09;
	});
	const read = (/** @type {Float32Array} */ f, /** @type {number} */ x, /** @type {number} */ y) => f[Math.min(H - 1, Math.max(0, y)) * W + Math.min(W - 1, Math.max(0, x))];
	/** Blur along rows and then columns, which gives the same picture for far less work. @param {Float32Array} f @param {number} r */
	const blur = (f, r) => {
		const k = Array.from({ length: 2 * r + 1 }, (_, i) => Math.exp(-(((i - r) / (r * 0.5 + 0.3)) ** 2) / 2)), sum = k.reduce((a, b) => a + b, 0);
		const one = (/** @type {Float32Array} */ g, /** @type {number} */ dx, /** @type {number} */ dy) => g.map((_, i) => { const x = i % W, y = Math.floor(i / W); let s = 0; for (let j = -r; j <= r; j++) s += read(g, x + dx * j, y + dy * j) * k[j + r]; return s / sum; });
		return one(one(f, 1, 0), 0, 1);
	};
	$effect(() => {
		const r = Math.round(size), soft = blur(base, r), glow = kind === 'Glare' ? blur(base.map((v) => Math.max(0, v - 1)), r * 2) : soft, how = kind;
		paint(canvas, (x, y) => {
			const i = y * W + x, v = base[i];
			const out = how === 'Original' ? v : how === 'Blur' ? soft[i] : how === 'Sharpen' ? v + (v - soft[i]) * 1.3 : how === 'Edges' ? Math.hypot(read(base, x + 1, y) - read(base, x - 1, y), read(base, x, y + 1) - read(base, x, y - 1)) : v + glow[i] * 1.6;
			return [out, out * 0.93, out * 0.8 + 0.03].map((c) => Math.min(1, Math.max(0, c)));
		});
	});
	const SAY = /** @type {Record<string, string>} */ ({ Original: 'The picture. The lamps are 4 times brighter than the screen can show, and the file remembers that.', Blur: 'Each pixel is the average of its neighbours. A bigger size reads more of them.', Sharpen: 'Add back what the blur took away. Edges get a push on both sides.', Edges: 'How different each pixel is from the next one. Flat areas turn black.', Glare: 'Keep only what is brighter than 1, blur that, and add it on top. That is bloom.' });
</script>

<div class="viz-body">
	<canvas bind:this={canvas} width={W} height={H} aria-label={kind}></canvas>
	<div class="viz-controls"><Choice options={Object.keys(SAY)} bind:value={kind} /><Slider label="Size" min={1} max={14} step={1} bind:value={size} unit="px" /></div>
	<p class="small" style="margin: 0">{SAY[kind]}</p>
</div>

<style>canvas { width: 100%; border-radius: 8px; display: block; }</style>
