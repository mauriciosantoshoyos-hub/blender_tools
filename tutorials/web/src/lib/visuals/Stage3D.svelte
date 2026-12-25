<!-- A small 3D view that can be turned by dragging. Not in the catalog: other visuals draw with it. -->
<script>
	import { project, normal, dot, unit, mean } from './solid.js';
	/** @typedef {{ p: import('./solid.js').V3[], color?: string, stroke?: string, alpha?: number, flat?: boolean, back?: string }} Face */
	/** @typedef {{ a: import('./solid.js').V3, b: import('./solid.js').V3, color?: string, width?: number, dash?: number[], top?: boolean }} Line */
	/** @typedef {{ p: import('./solid.js').V3, color?: string, size?: number, text?: string, top?: boolean }} Dot */
	/** @type {{ faces?: Face[], lines?: Line[], dots?: Dot[], h?: number, zoom?: number, target?: import('./solid.js').V3, yaw?: number, pitch?: number, floor?: number, axes?: boolean, still?: boolean, label?: string, onpoint?: (x: number, y: number, view: import('./solid.js').View, kind: string) => boolean | void }} */
	let { faces = [], lines = [], dots = [], h = 300, zoom = 70, target = [0, 0, 0], yaw = $bindable(30), pitch = $bindable(24), floor = 0, axes = false, still = false, label = '3D view', onpoint } = $props();
	const W = 640;
	/** @type {HTMLCanvasElement | undefined} */
	let canvas = $state();
	let theme = $state(0);
	let view = $derived({ yaw, pitch, zoom, target, w: W, h });
	const LIGHT = unit([-0.5, -0.8, 1.1]);

	$effect(() => {
		// Colors come from the theme, so draw again when it changes.
		const seen = new MutationObserver(() => theme++);
		seen.observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme'] });
		return () => seen.disconnect();
	});

	$effect(() => {
		void theme;
		const g = canvas?.getContext('2d');
		if (!g || !canvas) return;
		const css = getComputedStyle(canvas);
		const real = (/** @type {string} */ c) => (c.startsWith('--') ? css.getPropertyValue(c).trim() : c);
		const k = 2;
		g.setTransform(k, 0, 0, k, 0, 0);
		g.clearRect(0, 0, W, h);
		g.lineJoin = 'round';
		/** @type {{ depth: number, draw: () => void }[]} */
		const jobs = [];
		const stroke = (/** @type {import('./solid.js').V3} */ a, /** @type {import('./solid.js').V3} */ b, /** @type {string} */ color, width = 1, /** @type {number[]} */ dash = [], alpha = 1) => {
			const p = project(a, view), q = project(b, view);
			g.globalAlpha = alpha; g.strokeStyle = real(color); g.lineWidth = width; g.setLineDash(dash);
			g.beginPath(); g.moveTo(p.x, p.y); g.lineTo(q.x, q.y); g.stroke();
			g.setLineDash([]); g.globalAlpha = 1;
		};
		if (floor) for (let i = -floor; i <= floor; i++) { stroke([i, -floor, 0], [i, floor, 0], '--grid'); stroke([-floor, i, 0], [floor, i, 0], '--grid'); }
		if (axes) { stroke([-floor || -2, 0, 0], [floor || 2, 0, 0], '#e5484d', 1.5); stroke([0, -floor || -2, 0], [0, floor || 2, 0], '#3fae5a', 1.5); }
		for (const f of faces) {
			const ps = f.p.map((p) => project(p, view));
			const n = normal(f.p);
			let area = 0;
			ps.forEach((p, i) => { const q = ps[(i + 1) % ps.length]; area += p.x * q.y - q.x * p.y; });
			const away = area > 0;
			const lit = f.flat ? 1 : 0.42 + 0.58 * Math.max(0, dot(n, LIGHT) * (away ? -1 : 1));
			jobs.push({ depth: project(mean(f.p), view).depth, draw: () => {
				g.beginPath(); ps.forEach((p, i) => (i ? g.lineTo(p.x, p.y) : g.moveTo(p.x, p.y))); g.closePath();
				g.globalAlpha = f.alpha ?? 1;
				g.fillStyle = real(away && f.back ? f.back : f.color ?? '#a9b4c6'); g.fill();
				g.globalAlpha = (f.alpha ?? 1) * (1 - lit) * 0.85; g.fillStyle = '#0b1020'; g.fill();
				g.globalAlpha = f.alpha ?? 1;
				if (f.stroke !== 'none') { g.strokeStyle = real(f.stroke ?? 'rgb(20 26 40 / 0.55)'); g.lineWidth = 1; g.stroke(); }
				g.globalAlpha = 1;
			} });
		}
		for (const l of lines) jobs.push({ depth: l.top ? -99 : project(mean([l.a, l.b]), view).depth - 0.02, draw: () => stroke(l.a, l.b, l.color ?? '--text', l.width ?? 2, l.dash) });
		for (const d of dots) {
			const p = project(d.p, view);
			jobs.push({ depth: d.top ? -100 : p.depth - 0.05, draw: () => {
				if (d.size !== 0) { g.beginPath(); g.arc(p.x, p.y, d.size ?? 4, 0, 7); g.fillStyle = real(d.color ?? '--accent'); g.fill(); g.strokeStyle = 'rgb(0 0 0 / 0.45)'; g.lineWidth = 1; g.stroke(); }
				if (d.text) { g.font = '600 13px ' + css.fontFamily; g.lineWidth = 3; g.strokeStyle = real('--panel'); g.strokeText(d.text, p.x + 8, p.y - 7); g.fillStyle = real(d.color && d.size === 0 ? d.color : '--text'); g.fillText(d.text, p.x + 8, p.y - 7); }
			} });
		}
		jobs.sort((a, b) => b.depth - a.depth).forEach((j) => j.draw());
	});

	/** @type {{ x: number, y: number, mine: boolean } | null} */
	let grab = null;
	const spot = (/** @type {PointerEvent} */ e) => {
		const r = /** @type {HTMLCanvasElement} */ (canvas).getBoundingClientRect();
		return [((e.clientX - r.left) / r.width) * W, ((e.clientY - r.top) / r.height) * h];
	};
	const down = (/** @type {PointerEvent} */ e) => {
		const [x, y] = spot(e);
		canvas?.setPointerCapture(e.pointerId);
		grab = { x: e.clientX, y: e.clientY, mine: !!onpoint?.(x, y, view, 'down') };
	};
	const move = (/** @type {PointerEvent} */ e) => {
		if (!grab) return;
		if (grab.mine) { const [x, y] = spot(e); onpoint?.(x, y, view, 'move'); return; }
		if (still) return;
		yaw -= (e.clientX - grab.x) * 0.5;
		pitch = Math.min(89, Math.max(-20, pitch + (e.clientY - grab.y) * 0.4));
		grab = { ...grab, x: e.clientX, y: e.clientY };
	};
	const up = () => { if (grab?.mine) onpoint?.(0, 0, view, 'up'); grab = null; };
	const keys = (/** @type {KeyboardEvent} */ e) => {
		if (still) return;
		const d = { ArrowLeft: [6, 0], ArrowRight: [-6, 0], ArrowUp: [0, 5], ArrowDown: [0, -5] }[e.key];
		if (d) { e.preventDefault(); yaw += d[0]; pitch = Math.min(89, Math.max(-20, pitch + d[1])); }
	};
</script>

<!-- svelte-ignore a11y_no_noninteractive_tabindex -->
<canvas bind:this={canvas} width={W * 2} height={h * 2} class:turns={!still} style="aspect-ratio: {W} / {h}" tabindex="0" aria-label="{label}. Drag, or use the arrow keys, to turn it." onpointerdown={down} onpointermove={move} onpointerup={up} onpointercancel={up} onkeydown={keys}></canvas>

<style>
	canvas { width: 100%; display: block; touch-action: pan-y; border-radius: 8px; background: radial-gradient(circle at 50% 35%, var(--panel-2), var(--panel)); }
	.turns { cursor: grab; }
	.turns:active { cursor: grabbing; }
</style>
