<!-- Two ways to pose an arm: turn each joint, or place the hand. -->
<script>
	import Choice from './Choice.svelte';
	import Slider from './Slider.svelte';
	let way = $state('IK'), a = $state(-35), b = $state(60), side = $state('Elbow down');
	let hand = $state({ x: 395, y: 96 });
	let held = false;
	/** @type {SVGSVGElement | undefined} */
	let svg = $state();
	const S = { x: 200, y: 130 }, L1 = 120, L2 = 108;
	let joints = $derived.by(() => {
		if (way === 'FK') { const p = (a * Math.PI) / 180, q = p + (b * Math.PI) / 180, e = { x: S.x + L1 * Math.cos(p), y: S.y + L1 * Math.sin(p) }; return { e, h: { x: e.x + L2 * Math.cos(q), y: e.y + L2 * Math.sin(q) }, reach: true }; }
		const dx = hand.x - S.x, dy = hand.y - S.y, far = Math.hypot(dx, dy), d = Math.min(L1 + L2 - 0.01, Math.max(Math.abs(L1 - L2) + 0.01, far)), base = Math.atan2(dy, dx);
		const bend = Math.acos((L1 * L1 + d * d - L2 * L2) / (2 * L1 * d)) * (side === 'Elbow down' ? 1 : -1), p = base + bend;
		return { e: { x: S.x + L1 * Math.cos(p), y: S.y + L1 * Math.sin(p) }, h: { x: S.x + d * Math.cos(base), y: S.y + d * Math.sin(base) }, reach: far <= L1 + L2 };
	});
	const move = (/** @type {PointerEvent} */ e) => { if (!held || !svg) return; const r = svg.getBoundingClientRect(); hand = { x: ((e.clientX - r.left) / r.width) * 600, y: ((e.clientY - r.top) / r.height) * 270 }; };
</script>

<div class="viz-body">
	<svg bind:this={svg} class="viz-svg" viewBox="0 0 600 270" style="overflow: hidden" role="group" aria-label="An arm" onpointermove={move} onpointerup={() => (held = false)} onpointerleave={() => (held = false)}>
		<circle cx={S.x} cy={S.y} r={L1 + L2} fill="none" stroke="var(--grid)" stroke-dasharray="5 5" />
		<rect x="120" y="100" width="66" height="150" rx="20" fill="var(--panel-2)" stroke="var(--line)" /><circle cx="153" cy="72" r="27" fill="var(--panel-2)" stroke="var(--line)" />
		<line x1={S.x} y1={S.y} x2={joints.e.x} y2={joints.e.y} stroke="var(--c1)" stroke-width="26" stroke-linecap="round" /><line x1={joints.e.x} y1={joints.e.y} x2={joints.h.x} y2={joints.h.y} stroke="var(--c3)" stroke-width="21" stroke-linecap="round" />
		<circle cx={S.x} cy={S.y} r="7" fill="#fff" stroke="#222" /><circle cx={joints.e.x} cy={joints.e.y} r="7" fill="#fff" stroke="#222" /><circle cx={joints.h.x} cy={joints.h.y} r="13" fill="var(--c2)" />
		{#if way === 'IK'}<rect x={hand.x - 14} y={hand.y - 14} width="28" height="28" rx="5" fill="var(--c5)" fill-opacity="0.35" stroke="var(--c5)" stroke-width="3" style="cursor: grab; touch-action: none" role="presentation" onpointerdown={(e) => { e.preventDefault(); held = true; }} />{/if}
	</svg>
	<div class="viz-controls">
		<Choice options={[['IK', 'IK: place the hand'], ['FK', 'FK: turn the joints']]} bind:value={way} />
		{#if way === 'FK'}<Slider label="Shoulder" min={-150} max={120} step={1} bind:value={a} unit="°" /><Slider label="Elbow" min={-140} max={140} step={1} bind:value={b} unit="°" />{:else}<Choice options={['Elbow down', 'Elbow up']} bind:value={side} label="Pole" /><span class="small muted">{joints.reach ? 'Drag the yellow box.' : 'Too far: the arm goes straight.'}</span>{/if}
	</div>
</div>
