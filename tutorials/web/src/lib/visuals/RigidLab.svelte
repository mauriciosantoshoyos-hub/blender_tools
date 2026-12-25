<!-- Rigid bodies: mass, bounce and friction. -->
<script>
	import Slider from './Slider.svelte';
	import { frames, dice } from './frame.js';
	let bounce = $state(0.4), friction = $state(0.4), heavy = $state(3), steps = $state(4);
	const W = 600, H = 260;
	const drop = () => { const r = dice(3); return Array.from({ length: 22 }, (_, i) => ({ x: 170 + (i % 6) * 44 + r() * 10, y: -10 - Math.floor(i / 6) * 46, vx: 0, vy: 0, a: 0, r: 13 + r() * 9, big: false })); };
	let balls = drop(), shown = $state.raw(balls.map((b) => ({ ...b })));
	const shoot = () => balls.push({ x: 20, y: 120, vx: 620, vy: -120, a: 0, r: 24, big: true });
	const weight = (/** @type {typeof balls[0]} */ b) => (b.big ? heavy : 1) * b.r * b.r;
	// In place: every pair is checked many times a second.
	const step = (/** @type {number} */ dt) => {
		const h = dt / steps;
		for (let n = 0; n < steps; n++) {
			for (const b of balls) {
				b.vy += 900 * h; b.x += b.vx * h; b.y += b.vy * h; b.a += (b.vx / b.r) * h;
				if (b.y > H - 14 - b.r) { b.y = H - 14 - b.r; if (b.vy > 0) b.vy = b.vy > 40 ? -b.vy * bounce : 0; b.vx *= Math.max(0, 1 - friction * 5 * h); }
				if (b.x < b.r) { b.x = b.r; b.vx = Math.abs(b.vx) * bounce; }
				if (b.x > W - b.r) { b.x = W - b.r; b.vx = -Math.abs(b.vx) * bounce; }
			}
			for (let i = 0; i < balls.length; i++) for (let j = i + 1; j < balls.length; j++) {
				const p = balls[i], q = balls[j], dx = q.x - p.x, dy = q.y - p.y, d = Math.hypot(dx, dy) || 0.01, over = p.r + q.r - d;
				if (over <= 0) continue;
				const nx = dx / d, ny = dy / d, mp = 1 / weight(p), mq = 1 / weight(q), all = mp + mq, v = (q.vx - p.vx) * nx + (q.vy - p.vy) * ny;
				p.x -= nx * over * (mp / all) * 0.8; p.y -= ny * over * (mp / all) * 0.8; q.x += nx * over * (mq / all) * 0.8; q.y += ny * over * (mq / all) * 0.8;
				if (v < 0) { const k = (-(1 + (v < -30 ? bounce : 0)) * v) / all; p.vx -= k * mp * nx; p.vy -= k * mp * ny; q.vx += k * mq * nx; q.vy += k * mq * ny; }
			}
		}
		shown = balls.map((b) => ({ ...b }));
	};
</script>

<div class="viz-body" use:frames={step}>
	<svg class="viz-svg" viewBox="0 0 {W} {H}" style="overflow: hidden" role="img" aria-label="Falling balls">
		<rect x="0" y={H - 14} width={W} height="14" fill="var(--axis)" opacity="0.5" />
		{#each shown as b, i (i)}<g transform="translate({b.x.toFixed(1)} {b.y.toFixed(1)}) rotate({((b.a * 180) / Math.PI).toFixed(0)})"><circle r={b.r} fill={b.big ? 'var(--c2)' : `var(--c${[1, 3, 4, 5, 6][i % 5]})`} stroke="rgb(0 0 0 / 0.4)" /><line x1="0" y1="0" x2={b.r} y2="0" stroke="#fff" stroke-width="2.5" /></g>{/each}
	</svg>
	<div class="viz-controls">
		<Slider label="Bounciness" min={0} max={0.95} bind:value={bounce} digits={2} /><Slider label="Friction" min={0} max={1} bind:value={friction} digits={2} /><Slider label="Orange ball's mass" min={0.2} max={12} bind:value={heavy} digits={2} unit="×" /><Slider label="Steps per frame" min={1} max={12} step={1} bind:value={steps} />
		<button class="viz-btn" onclick={shoot}>Throw a ball</button><button class="viz-btn" onclick={() => (balls = drop())}>Reset</button>
	</div>
</div>
