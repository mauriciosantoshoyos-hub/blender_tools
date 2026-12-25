<!-- A ball with the main Principled BSDF settings, worked out for every pixel as you drag. -->
<script>
	import Slider from './Slider.svelte';
	import { paint } from './frame.js';
	import { hsv, toSrgb } from './shape.js';
	/** @type {{ metallic?: number, roughness?: number, hue?: number }} */
	let { metallic = 0, roughness = 0.4, hue = 0.05 } = $props();
	let set = $state({ hue: -1, metal: -1, rough: -1, ior: 1.5, coat: 0, glass: 0 });
	let h = $derived(set.hue < 0 ? hue : set.hue), m = $derived(set.metal < 0 ? metallic : set.metal), r = $derived(set.rough < 0 ? roughness : set.rough);
	/** @type {HTMLCanvasElement | undefined} */
	let canvas = $state();
	/** The room: a dark floor, a pale wall, a big soft lamp and a strip. BLUR spreads the lamps out. @param {number[]} d @param {number} blur */
	const room = (d, blur) => {
		const up = d[2], base = 0.12 + 0.35 * Math.max(0, Math.min(1, 0.5 + up / (0.15 + blur) / 2));
		const lamp = (/** @type {number[]} */ c, /** @type {number} */ size, /** @type {number} */ power) => {
			const a = Math.acos(Math.min(1, Math.max(-1, d[0] * c[0] + d[1] * c[1] + d[2] * c[2]))), w = size + blur * 1.3;
			return power * (size / w) ** 1.6 * Math.max(0, Math.min(1, (w - a) / (0.04 + blur * 1.1)));
		};
		const l = lamp([-0.52, -0.55, 0.65], 0.34, 7) + lamp([0.85, -0.3, 0.43], 0.16, 4);
		const check = up < 0 ? (0.5 + 0.5 * Math.sign(Math.sin((d[0] / -up) * 3) * Math.sin((d[1] / -up) * 3))) * 0.22 * Math.max(0, 1 - blur * 2.2) : 0;
		return base + l + check;
	};
	$effect(() => {
		const col = hsv(h, 0.78, 0.85).map((v) => v ** 2.2), f0 = ((set.ior - 1) / (set.ior + 1)) ** 2, coat = set.coat, glass = set.glass;
		paint(canvas, (px, py, w, hh) => {
			const x = ((px + 0.5) / w - 0.5) * 2 * (w / hh) * 1.12, z = -((py + 0.5) / hh - 0.5) * 2.24, q = x * x + z * z;
			if (q > 1) { const g = 0.16 + 0.1 * (z > -0.75 ? 1 : 0.4) - Math.max(0, 0.12 - Math.hypot(x, (z + 1.02) * 5) * 0.09); return [g, g * 1.03, g * 1.1].map(toSrgb); }
			const y = -Math.sqrt(1 - q), n = [x, y, z], cos = -y;
			const refl = [2 * cos * n[0], 2 * cos * n[1] + 1, 2 * cos * n[2]];
			const fres = (/** @type {number} */ f) => f + (1 - f) * (1 - cos) ** 5;
			const spec = room(refl, r), soft = room(n, 1), edge = fres(f0) * (1 - r * 0.5);
			const bent = [-x * 0.7, 1 - q * 0.5, -z * 0.7], bl = Math.hypot(...bent), seen = room(bent.map((v) => v / bl), r);
			const clear = coat * fres(0.04) * room(refl, 0.03);
			return col.map((c) => {
				const plastic = (c * soft * 0.62 * (1 - glass) + (0.25 + 0.75 * c) * seen * glass) * (1 - edge) + spec * edge;
				const metal = spec * (c + (1 - c) * (1 - cos) ** 5);
				const v = plastic * (1 - m) + metal * m + clear;
				return toSrgb(v / (1 + v * 0.28));
			});
		});
	});
</script>

<div class="viz-body">
	<canvas bind:this={canvas} width="400" height="240" aria-label="The shaded ball"></canvas>
	<div class="viz-controls">
		<Slider label="Base color" min={0} max={0.99} bind:value={() => h, (v) => (set.hue = v)} format={(v) => `${Math.round(v * 360)}°`} />
		<Slider label="Metallic" min={0} max={1} bind:value={() => m, (v) => (set.metal = v)} digits={2} />
		<Slider label="Roughness" min={0} max={1} bind:value={() => r, (v) => (set.rough = v)} digits={2} />
		<Slider label="IOR" min={1} max={2.6} bind:value={set.ior} digits={2} />
		<Slider label="Transmission" min={0} max={1} bind:value={set.glass} digits={2} />
		<Slider label="Coat" min={0} max={1} bind:value={set.coat} digits={2} />
	</div>
	<div class="viz-controls">
		{#each [['Plastic', 0, 0.35, 0.05, 0, 0], ['Gold', 1, 0.22, 0.12, 0, 0], ['Brushed steel', 1, 0.5, -2, 0, 0], ['Rubber', 0, 0.9, 0.62, 0, 0], ['Glass', 0, 0.02, 0.5, 1, 0], ['Car paint', 0.4, 0.45, 0, 0, 1]] as [name, a, b, c, g, k] (name)}
			<button class="viz-btn" onclick={() => (set = { ...set, metal: +a, rough: +b, hue: +c < -1 ? 0.6 : +c, glass: +g, coat: +k, ior: 1.5 })}>{name}</button>
		{/each}
	</div>
</div>

<style>canvas { width: 100%; max-width: 40rem; margin: 0 auto; border-radius: 8px; display: block; }</style>
