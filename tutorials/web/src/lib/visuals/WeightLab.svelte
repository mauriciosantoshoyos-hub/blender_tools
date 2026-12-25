<!-- Skinning: each point follows two bones by weight. The blend at the joint makes or breaks the bend. -->
<script>
	import Slider from './Slider.svelte';
	let angle = $state(70), soft = $state(0.35), keep = $state(false), fix = $state(0);
	const N = 34, R = 34, J = { x: 300, y: 150 };
	const weight = (/** @type {number} */ x) => { const t = soft < 0.02 ? (x > 0 ? 1 : 0) : Math.min(1, Math.max(0, x / (soft * 200) + 0.5)); return t * t * (3 - 2 * t); };
	const point = (/** @type {number} */ x, /** @type {number} */ side) => {
		const w = weight(x), a = (-angle * Math.PI) / 180, y = side * R;
		if (keep) { const b = a * w; const p = { x: x * Math.cos(b) - y * Math.sin(b), y: x * Math.sin(b) + y * Math.cos(b) }; return { x: J.x + p.x, y: J.y + p.y, w }; }
		const p = { x: x * Math.cos(a) - y * Math.sin(a), y: x * Math.sin(a) + y * Math.cos(a) }, near = Math.exp(-((x / 34) ** 2)) * fix * Math.min(1, angle / 90) * 24;
		return { x: J.x + x * (1 - w) + p.x * w + Math.sin(a / 2) * -side * near, y: J.y + y * (1 - w) + p.y * w + Math.cos(a / 2) * side * near, w };
	};
	let rows = $derived(Array.from({ length: N + 1 }, (_, i) => { const x = -200 + (i / N) * 400; return { a: point(x, -1), b: point(x, 1) }; }));
	const tint = (/** @type {number} */ w) => `hsl(${235 - 235 * w} 80% 55%)`;
	let tip = $derived({ x: J.x + 200 * Math.cos((-angle * Math.PI) / 180), y: J.y + 200 * Math.sin((-angle * Math.PI) / 180) });
</script>

<div class="viz-body">
	<svg class="viz-svg" viewBox="60 -50 480 260" role="img" aria-label="A bending arm">
		{#each rows.slice(1) as r, i (i)}<polygon points="{rows[i].a.x},{rows[i].a.y} {r.a.x},{r.a.y} {r.b.x},{r.b.y} {rows[i].b.x},{rows[i].b.y}" fill={tint((r.a.w + rows[i].a.w) / 2)} stroke="rgb(0 0 0 / 0.35)" />{/each}
		<line x1="110" y1={J.y} x2={J.x} y2={J.y} stroke="#fff" stroke-width="5" stroke-linecap="round" /><line x1={J.x} y1={J.y} x2={tip.x} y2={tip.y} stroke="#fff" stroke-width="5" stroke-linecap="round" /><circle cx={J.x} cy={J.y} r="7" fill="#fff" stroke="#222" />
	</svg>
	<div class="viz-controls">
		<Slider label="Bend" min={0} max={130} step={1} bind:value={angle} unit="°" />
		<Slider label="Blend width" min={0} max={1} bind:value={soft} digits={2} />
		<label><span><input type="checkbox" bind:checked={keep} /> Preserve Volume</span></label>
		{#if !keep}<Slider label="Corrective shape" min={0} max={1} bind:value={fix} digits={2} />{/if}
	</div>
	<div class="viz-readout"><span class="chip" style="background: hsl(235 80% 55% / 0.3)">Blue: weight 0 for the forearm</span><span class="chip" style="background: hsl(0 80% 55% / 0.3)">Red: weight 1</span></div>
</div>
