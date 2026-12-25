<!-- A node setup drawn like Blender's node editor. Click a node to read what it does. -->
<script>
	/** @typedef {{ id: string, x: number, y: number, title: string, kind?: string, in?: string[], out?: string[], text: string }} N */
	/** @type {{ nodes: N[], links: [string, string][] }} */
	let { nodes, links } = $props();
	let picked = $state('');
	const W = 134, HEAD = 24, ROW = 19;
	const KIND = /** @type {Record<string, string>} */ ({ geometry: '#1d8a6b', input: '#9c4a58', texture: '#a86a28', color: '#8a8a2c', vector: '#5a5ab8', convert: '#2f7da8', shader: '#3c8a3c', output: '#6b3440', filter: '#7a4aa0', group: '#3c6e4a', matte: '#a05a5a', field: '#8a3f9c' });
	const height = (/** @type {N} */ n) => HEAD + ((n.out?.length ?? 0) + (n.in?.length ?? 0)) * ROW + 8;
	let at = $derived(Object.fromEntries(nodes.map((n) => [n.id, n])));
	let box = $derived({ w: Math.max(...nodes.map((n) => n.x + W)) + 12, h: Math.max(...nodes.map((n) => n.y + height(n))) + 12 });
	/** @param {string} end @param {boolean} out */
	const socket = (end, out) => {
		const [id, name] = end.split('.'), n = at[id];
		if (!n) return { x: 0, y: 0 };
		const row = out ? (n.out ?? []).indexOf(name) : (n.out?.length ?? 0) + (n.in ?? []).indexOf(name);
		return { x: n.x + (out ? W : 0), y: n.y + HEAD + row * ROW + 12 };
	};
	const wire = (/** @type {[string, string]} */ [a, b]) => {
		const p = socket(a, true), q = socket(b, false), d = Math.max(24, Math.abs(q.x - p.x) / 2);
		return `M${p.x},${p.y}C${p.x + d},${p.y} ${q.x - d},${q.y} ${q.x},${q.y}`;
	};
	let shown = $derived(at[picked]);
</script>

<div class="viz-body">
	<div class="scroll">
		<svg viewBox="0 0 {box.w} {box.h}" style="min-width: {Math.min(box.w, 760) * 0.8}px" class="viz-svg" role="group" aria-label="Node setup">
			{#each links as l, i (i)}
				{@const near = picked && (l[0].startsWith(picked + '.') || l[1].startsWith(picked + '.'))}
				<path d={wire(l)} fill="none" stroke={near ? 'var(--accent)' : 'var(--axis)'} stroke-width={near ? 3.5 : 2} />
			{/each}
			{#each nodes as n (n.id)}
				<g role="button" tabindex="0" aria-label={n.title} onclick={() => (picked = n.id)} onkeydown={(e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); picked = n.id; } }}>
					<rect x={n.x} y={n.y} width={W} height={height(n)} rx="7" fill="var(--panel-2)" stroke={n.id === picked ? 'var(--accent)' : 'var(--line)'} stroke-width={n.id === picked ? 3 : 1.2} />
					<path d="M{n.x},{n.y + HEAD}v{7 - HEAD}a7,7 0 0 1 7,-7h{W - 14}a7,7 0 0 1 7,7v{HEAD - 7}z" fill={KIND[n.kind ?? ''] ?? '#566'} />
					<text x={n.x + 8} y={n.y + 16} font-size="12" font-weight="700" fill="#fff">{n.title}</text>
					{#each n.out ?? [] as s, i (s)}<text x={n.x + W - 9} y={n.y + HEAD + i * ROW + 16} font-size="11" text-anchor="end">{s}</text><circle cx={n.x + W} cy={n.y + HEAD + i * ROW + 12} r="4.5" fill="#d9b23c" stroke="#222" />{/each}
					{#each n.in ?? [] as s, i (s)}{@const y = n.y + HEAD + ((n.out?.length ?? 0) + i) * ROW}<text x={n.x + 9} y={y + 16} font-size="11">{s}</text><circle cx={n.x} cy={y + 12} r="4.5" fill="#d9b23c" stroke="#222" />{/each}
				</g>
			{/each}
		</svg>
	</div>
	<p aria-live="polite">{#if shown}<b>{shown.title}.</b> {shown.text}{:else}<span class="muted">Read it left to right. Click a node to see what it does.</span>{/if}</p>
</div>

<style>
	.scroll { overflow-x: auto; }
	g { cursor: pointer; }
	g:focus { outline: none; }
	g:focus-visible rect { stroke: var(--accent); stroke-width: 3; }
	p { margin: 0; min-height: 3.2em; }
</style>
