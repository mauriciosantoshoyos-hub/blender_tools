<!-- Path tracing in a flat room: follow light from the camera, bounce by bounce. -->
<script>
	import Slider from './Slider.svelte';
	import { dice } from './frame.js';
	let bounces = $state(4), rays = $state(14), seed = $state(1), aim = $state(12);
	const BOX = { x0: 40, y0: 20, x1: 560, y1: 270 }, LAMP = { x0: 230, x1: 370 }, BALL = { x: 400, y: 215, r: 40 }, CAM = { x: 75, y: 190 };
	/** Find what a ray hits first. @param {number} x @param {number} y @param {number} dx @param {number} dy */
	const hit = (x, y, dx, dy) => {
		let t = 1e9, n = [0, 0], what = '';
		for (const [k, nx, ny, name] of /** @type {[number, number, number, string][]} */ ([[(BOX.x0 - x) / dx, 1, 0, 'red wall'], [(BOX.x1 - x) / dx, -1, 0, 'green wall'], [(BOX.y0 - y) / dy, 0, 1, 'ceiling'], [(BOX.y1 - y) / dy, 0, -1, 'floor']])) if (k > 1e-6 && k < t) { t = k; n = [nx, ny]; what = name; }
		const ox = x - BALL.x, oy = y - BALL.y, b = ox * dx + oy * dy, c = ox * ox + oy * oy - BALL.r ** 2, d = b * b - c;
		if (d > 0) { const k = -b - Math.sqrt(d); if (k > 1e-6 && k < t) { t = k; n = [(ox + dx * k) / BALL.r, (oy + dy * k) / BALL.r]; what = 'ball'; } }
		const px = x + dx * t, py = y + dy * t;
		if (what === 'ceiling' && px > LAMP.x0 && px < LAMP.x1) what = 'lamp';
		return { x: px, y: py, n, what };
	};
	const TINT = /** @type {Record<string, string>} */ ({ 'red wall': '#e5484d', 'green wall': '#3fae5a', ceiling: '#9aa4b6', floor: '#9aa4b6', ball: '#4f86e0' });
	let paths = $derived.by(() => {
		const out = [];
		for (let i = 0; i < rays; i++) {
			const r = dice(seed * 97 + i * 13 + 1);
			let x = CAM.x, y = CAM.y;
			const a = ((aim + (r() - 0.5) * 2) * Math.PI) / 180;
			let dx = Math.cos(a), dy = Math.sin(a), lit = false;
			const pts = [{ x, y, c: '' }];
			for (let b = 0; b <= bounces; b++) {
				const h = hit(x, y, dx, dy);
				pts.push({ x: h.x, y: h.y, c: TINT[h.what] ?? '#ffc94a' });
				if (h.what === 'lamp') { lit = true; break; }
				const s = 2 * r() - 1, tx = -h.n[1], ty = h.n[0], k = Math.sqrt(1 - s * s);
				[x, y, dx, dy] = [h.x + h.n[0] * 0.01, h.y + h.n[1] * 0.01, h.n[0] * k + tx * s, h.n[1] * k + ty * s];
			}
			out.push({ pts, lit });
		}
		return out;
	});
	let found = $derived(paths.filter((p) => p.lit).length);
</script>

<div class="viz-body">
	<svg class="viz-svg" viewBox="0 0 600 290" role="img" aria-label="Light paths in a room">
		<rect x="40" y="20" width="520" height="250" fill="var(--panel-2)" />
		<line x1="40" y1="20" x2="40" y2="270" stroke="#e5484d" stroke-width="7" /><line x1="560" y1="20" x2="560" y2="270" stroke="#3fae5a" stroke-width="7" />
		<line x1="40" y1="270" x2="560" y2="270" stroke="var(--axis)" stroke-width="5" /><line x1="40" y1="20" x2="560" y2="20" stroke="var(--axis)" stroke-width="5" />
		<rect x={LAMP.x0} y="13" width="140" height="12" rx="3" fill="#ffc94a" />
		<circle cx={BALL.x} cy={BALL.y} r={BALL.r} fill="#4f86e0" />
		{#each paths as p, i (i)}
			<polyline points={p.pts.map((q) => `${q.x},${q.y}`).join(' ')} fill="none" stroke={p.lit ? '#f0a91c' : 'var(--axis)'} stroke-width={p.lit ? 2.6 : 1.1} opacity={p.lit ? 1 : 0.55} />
			{#each p.pts.slice(1) as q, j (j)}<circle cx={q.x} cy={q.y} r="4" fill={q.c} stroke="#222" stroke-width="0.7" />{/each}
		{/each}
		<path d="M{CAM.x - 26},{CAM.y - 12}h20v24h-20zM{CAM.x - 6},{CAM.y - 4}l8,-7v22l-8,-7z" fill="var(--text)" />
	</svg>
	<div class="viz-controls">
		<Slider label="Max bounces" min={0} max={8} step={1} bind:value={bounces} />
		<Slider label="Samples" min={1} max={40} step={1} bind:value={rays} />
		<Slider label="Look" min={-35} max={24} step={1} bind:value={aim} unit="°" />
		<button class="viz-btn" onclick={() => (seed += 1)}>Roll again</button>
	</div>
	<div class="viz-readout"><span class="chip"><b>Found the lamp</b> {found} of {rays}</span><span class="chip"><b>This pixel's brightness</b> {((found / rays) * 100).toFixed(0)}%</span></div>
</div>
