<!-- Particles and force fields: born, pushed around, gone. -->
<script>
	import Slider from './Slider.svelte';
	import Choice from './Choice.svelte';
	import { frames, dice } from './frame.js';
	import { perlin } from './shape.js';
	/** @type {{ field?: string }} */
	let { field = 'None' } = $props();
	let chosen = $state(''), rate = $state(90), life = $state(2.4), speed = $state(150), spread = $state(0.35), gravity = $state(0.6), force = $state(0.6);
	let kind = $derived(chosen || field);
	/** @type {{ x: number, y: number, vx: number, vy: number, age: number, max: number }[]} */
	let all = [];
	let left = 0, time = 0;
	const r = dice(11);
	/** @type {HTMLCanvasElement | undefined} */
	let canvas = $state();
	const C = { x: 420, y: 120 };
	const push = (/** @type {{ x: number, y: number }} */ p) => {
		const dx = p.x - C.x, dy = p.y - C.y, d = Math.hypot(dx, dy) + 12, k = force * 24000 / (d + 40);
		if (kind === 'Force') return [(dx / d) * k, (dy / d) * k];
		if (kind === 'Attract') return [(-dx / d) * k, (-dy / d) * k];
		if (kind === 'Vortex') return [(-dy / d) * k - (dx / d) * k * 0.4, (dx / d) * k - (dy / d) * k * 0.4];
		if (kind === 'Wind') return [-force * 260, 0];
		if (kind === 'Turbulence') return [perlin(p.x / 55, p.y / 55 + time * 0.4) * force * 1500, perlin(p.x / 55 + 40, p.y / 55 - time * 0.4) * force * 1500];
		return [0, 0];
	};
	const step = (/** @type {number} */ dt) => {
		time += dt; left += rate * dt;
		for (; left > 1; left--) { const a = -0.5 + (r() - 0.5) * spread * 4, v = speed * (1 - spread * 0.5 * r()); all.push({ x: 70, y: 190 + (r() - 0.5) * 30, vx: v * Math.cos(a) * 1.6, vy: v * Math.sin(a) * 1.6, age: 0, max: life * (0.75 + r() * 0.5) }); }
		for (const p of all) { const [fx, fy] = push(p); p.vx += fx * dt; p.vy += (fy + gravity * 260) * dt; if (kind === 'Drag') { p.vx *= 1 - force * 4 * dt; p.vy *= 1 - force * 4 * dt; } p.x += p.vx * dt; p.y += p.vy * dt; p.age += dt; if (p.y > 256) { p.y = 256; p.vy *= -0.35; p.vx *= 0.8; } }
		all = all.filter((p) => p.age < p.max);
		const g = canvas?.getContext('2d');
		if (!g) return;
		g.setTransform(2, 0, 0, 2, 0, 0); g.clearRect(0, 0, 600, 270);
		for (const p of all) { const k = p.age / p.max; g.globalAlpha = 1 - k * k; g.fillStyle = `hsl(${40 - 40 * k} 95% ${60 - 15 * k}%)`; g.beginPath(); g.arc(p.x, p.y, 3.6 - 1.6 * k, 0, 7); g.fill(); }
		g.globalAlpha = 1;
	};
</script>

<div class="viz-body" use:frames={step}>
	<div class="box"><canvas bind:this={canvas} width="1200" height="540" aria-label="Particles"></canvas><span class="from">Emitter</span>{#if !['None', 'Wind', 'Turbulence', 'Drag'].includes(kind)}<span class="field">{kind}</span>{/if}</div>
	<div class="viz-controls">
		<Choice options={['None', 'Force', 'Attract', 'Vortex', 'Wind', 'Turbulence', 'Drag']} bind:value={() => kind, (v) => (chosen = v)} label="Field" />
		{#if kind !== 'None'}<Slider label="Strength" min={0} max={1.5} bind:value={force} digits={2} />{/if}
		<Slider label="Per second" min={5} max={300} step={1} bind:value={rate} /><Slider label="Lifetime" min={0.4} max={5} bind:value={life} digits={2} unit="s" /><Slider label="Speed" min={0} max={300} step={1} bind:value={speed} /><Slider label="Randomness" min={0} max={1} bind:value={spread} digits={2} /><Slider label="Gravity" min={-0.5} max={1.5} bind:value={gravity} digits={2} />
	</div>
</div>

<style>
	.box { position: relative; } canvas { width: 100%; display: block; border-radius: 8px; background: #141925; }
	.from, .field { position: absolute; font-size: 0.75rem; color: #fff; padding: 0.05rem 0.45rem; border-radius: 99px; }
	.from { left: 5%; top: 78%; background: #e0663a; } .field { left: 70%; top: 44%; transform: translate(-50%, -50%); background: #4a7df0; }
</style>
