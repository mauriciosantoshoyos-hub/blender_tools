<!-- UVs decide which part of the picture lands on a face. Drag the corners on the picture. -->
<script>
	let uv = $state([[0.15, 0.85], [0.55, 0.85], [0.55, 0.45], [0.15, 0.45]]);
	let drag = -1;
	/** @type {SVGSVGElement | undefined} */
	let svg = $state();
	const N = 14, S = 220;
	/** The picture itself, as a function: a numbered checker with a sun. @param {number} u @param {number} v */
	const pic = (u, v) => {
		if (u < 0 || u > 1 || v < 0 || v > 1) return '#2a2f3a';
		if (Math.hypot(u - 0.72, v - 0.28) < 0.15) return '#ffb02e';
		return (Math.floor(u * 8) + Math.floor(v * 8)) % 2 ? `hsl(${200 + 120 * u} 60% 58%)` : `hsl(${200 + 120 * u} 45% 82%)`;
	};
	const cells = Array.from({ length: N * N }, (_, i) => [i % N, Math.floor(i / N)]);
	const mix = (/** @type {number} */ s, /** @type {number} */ t) => [0, 1].map((k) => (uv[0][k] * (1 - s) + uv[1][k] * s) * (1 - t) + (uv[3][k] * (1 - s) + uv[2][k] * s) * t);
	const move = (/** @type {PointerEvent} */ e) => {
		if (drag < 0 || !svg) return;
		const r = svg.getBoundingClientRect(), x = ((e.clientX - r.left) / r.width) * 600, y = ((e.clientY - r.top) / r.height) * 270;
		uv[drag] = [Math.min(1.05, Math.max(-0.05, (x - 40) / S)), Math.min(1.05, Math.max(-0.05, (y - 34) / S))];
	};
	const SETS = { Even: [[0.15, 0.85], [0.55, 0.85], [0.55, 0.45], [0.15, 0.45]], Stretched: [[0.05, 0.95], [0.95, 0.95], [0.95, 0.75], [0.05, 0.75]], Bigger: [[0, 1], [1, 1], [1, 0], [0, 0]], Turned: [[0.5, 0.95], [0.9, 0.55], [0.5, 0.15], [0.1, 0.55]] };
</script>

<div class="viz-body">
	<svg bind:this={svg} class="viz-svg" viewBox="0 0 600 270" role="group" aria-label="A picture and the face it is put on" onpointermove={move} onpointerup={() => (drag = -1)} onpointerleave={() => (drag = -1)}>
		<text class="svg-muted" x="40" y="24">The picture, with the face's UVs on it</text><text class="svg-muted" x="330" y="24">What you see on the face</text>
		{#each cells as [i, j] (i + j * N)}
			<rect x={40 + (i / N) * S} y={34 + (j / N) * S} width={S / N + 0.6} height={S / N + 0.6} fill={pic((i + 0.5) / N, (j + 0.5) / N)} />
			{@const q = mix((i + 0.5) / N, 1 - (j + 0.5) / N)}
			<rect x={330 + (i / N) * S} y={34 + (j / N) * S} width={S / N + 0.6} height={S / N + 0.6} fill={pic(q[0], q[1])} />
		{/each}
		<rect x="330" y="34" width={S} height={S} fill="none" stroke="var(--accent)" stroke-width="3" />
		<polygon points={uv.map(([u, v]) => `${40 + u * S},${34 + v * S}`).join(' ')} fill="var(--accent)" fill-opacity="0.18" stroke="var(--accent)" stroke-width="3" />
		{#each uv as [u, v], i (i)}<circle cx={40 + u * S} cy={34 + v * S} r="8" fill="#ffb02e" stroke="#222" style="cursor: grab; touch-action: none" role="slider" tabindex="0" aria-valuenow={u} aria-label="Corner {i + 1}" onpointerdown={(e) => { e.preventDefault(); drag = i; }} onkeydown={(e) => { const d = { ArrowLeft: [-0.03, 0], ArrowRight: [0.03, 0], ArrowUp: [0, -0.03], ArrowDown: [0, 0.03] }[e.key]; if (d) { e.preventDefault(); uv[i] = [uv[i][0] + d[0], uv[i][1] + d[1]]; } }} />{/each}
	</svg>
	<div class="viz-controls">{#each Object.entries(SETS) as [name, set] (name)}<button class="viz-btn" onclick={() => (uv = set.map((p) => [...p]))}>{name}</button>{/each}</div>
</div>
