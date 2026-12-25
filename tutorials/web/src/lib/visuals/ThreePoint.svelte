<!-- Lighting a ball: switch lamps on one at a time. -->
<script>
	import Slider from './Slider.svelte';
	import { paint } from './frame.js';
	import { toSrgb } from './shape.js';
	let lamps = $state([{ name: 'Key', on: true, angle: -50, up: 38, power: 1, warm: 0.25 }, { name: 'Fill', on: false, angle: 55, up: 12, power: 0.25, warm: -0.25 }, { name: 'Rim', on: false, angle: 155, up: 40, power: 1.4, warm: 0 }]);
	let k = $state(0);
	/** @type {HTMLCanvasElement | undefined} */
	let canvas = $state();
	const dir = (/** @type {number} */ angle, /** @type {number} */ up) => { const a = (angle * Math.PI) / 180, b = (up * Math.PI) / 180; return [Math.sin(a) * Math.cos(b), -Math.cos(a) * Math.cos(b), Math.sin(b)]; };
	$effect(() => {
		const on = lamps.filter((l) => l.on).map((l) => ({ d: dir(l.angle, l.up), c: [1 + l.warm * 0.5, 1, 1 - l.warm * 0.9].map((v) => v * l.power) }));
		paint(canvas, (px, py, w, h) => {
			const x = ((px + 0.5) / w - 0.5) * 2.5 * (w / h), z = -((py + 0.5) / h - 0.5) * 2.5, q = x * x + z * z;
			if (q > 1) return [0.045, 0.05, 0.065].map(toSrgb);
			const y = -Math.sqrt(1 - q), sum = [0.006, 0.007, 0.01];
			for (const l of on) {
				const f = Math.max(0, x * l.d[0] + y * l.d[1] + z * l.d[2]), hv = [l.d[0], l.d[1] - 1, l.d[2]], hl = Math.hypot(...hv), s = Math.max(0, (x * hv[0] + y * hv[1] + z * hv[2]) / hl) ** 60 * 0.6;
				for (let i = 0; i < 3; i++) sum[i] += l.c[i] * (f * [0.62, 0.45, 0.36][i] + (f > 0 ? s : 0));
			}
			return sum.map((v) => toSrgb(v / (1 + 0.25 * v)));
		});
	});
	let lamp = $derived(lamps[k]);
</script>

<div class="viz-body">
	<div class="two">
		<canvas bind:this={canvas} width="260" height="220" aria-label="The lit ball"></canvas>
		<svg class="viz-svg" viewBox="-130 -120 260 240" role="group" aria-label="The set from above">
			<circle r="26" fill="var(--panel-2)" stroke="var(--axis)" /><path d="M-10,104h20l6,-14h-32z" fill="var(--text)" /><text y="118" text-anchor="middle" font-size="11" class="svg-muted">camera</text>
			{#each lamps as l, i (l.name)}
				{@const a = (l.angle * Math.PI) / 180}
				<g style="cursor: pointer" role="button" tabindex="0" aria-label={l.name} onclick={() => (k = i)} onkeydown={(e) => e.key === 'Enter' && (k = i)}>
					<line x1={Math.sin(a) * 86} y1={Math.cos(a) * 86} x2={Math.sin(a) * 30} y2={Math.cos(a) * 30} stroke={l.on ? '#f0a91c' : 'var(--line)'} stroke-width={1 + l.power * 3} />
					<circle cx={Math.sin(a) * 90} cy={Math.cos(a) * 90} r="12" fill={l.on ? '#ffc94a' : 'var(--panel-2)'} stroke={i === k ? 'var(--accent)' : 'var(--axis)'} stroke-width={i === k ? 3 : 1} /><text x={Math.sin(a) * 90} y={Math.cos(a) * 90 - 17} text-anchor="middle" font-size="12" font-weight="700">{l.name}</text>
				</g>
			{/each}
		</svg>
	</div>
	<div class="viz-controls">
		{#each lamps as l, i (l.name)}<label><span><input type="checkbox" bind:checked={l.on} onchange={() => (k = i)} /> {l.name}</span></label>{/each}
		<Slider label="{lamp.name}: power" min={0} max={2.5} bind:value={lamps[k].power} digits={2} />
		<Slider label="around" min={-180} max={180} step={1} bind:value={lamps[k].angle} unit="°" />
		<Slider label="height" min={-30} max={85} step={1} bind:value={lamps[k].up} unit="°" />
		<Slider label="cool to warm" min={-1} max={1} bind:value={lamps[k].warm} digits={2} />
	</div>
</div>

<style>
	.two { display: grid; grid-template-columns: 1.15fr 1fr; gap: 0.75rem; align-items: center; }
	canvas { width: 100%; border-radius: 8px; display: block; }
	@media (max-width: 34rem) { .two { grid-template-columns: 1fr; } }
</style>
