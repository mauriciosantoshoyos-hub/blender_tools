<!-- The modifier stack: each one works on what the one above it made. -->
<script>
	import Stage3D from './Stage3D.svelte';
	import { bar, array, mirror, twist, bend, subdivide, mapVerts } from './solid.js';
	/** @typedef {import('./solid.js').Mesh} Mesh */
	const DO = /** @type {Record<string, (m: Mesh) => Mesh>} */ ({
		Array: (m) => { const xs = m.verts.map((p) => p[0]); return array(m, 3, [Math.max(...xs) - Math.min(...xs) + 0.12, 0, 0]); },
		Twist: (m) => twist(m, 180),
		Bend: (m) => bend(m, 150),
		Mirror: (m) => mirror(mapVerts(m, ([x, y, z]) => [x + 0.02 - Math.min(...m.verts.map((p) => p[0])), y, z])),
		Subdivide: (m) => subdivide(m)
	});
	const TIP = /** @type {Record<string, string>} */ ({ Array: 'three in a row', Twist: 'half a turn over the whole length', Bend: 'curls the whole length', Mirror: 'adds the other half', Subdivide: 'rounds it off' });
	let stack = $state([{ name: 'Array', on: true }, { name: 'Twist', on: true }]);
	const base = bar([1, 0.62, 0.3], 8);
	const center = (/** @type {Mesh} */ m) => { const xs = m.verts.map((p) => p[0]), zs = m.verts.map((p) => p[2]), cx = (Math.max(...xs) + Math.min(...xs)) / 2, cz = (Math.max(...zs) + Math.min(...zs)) / 2; return mapVerts(m, ([x, y, z]) => [x - cx, y, z - cz]); };
	let mesh = $derived(center(stack.reduce((m, s) => (s.on && m.faces.length < 2500 ? DO[s.name](m) : m), base)));
	let faces = $derived(mesh.faces.map((f) => ({ p: f.map((i) => mesh.verts[i]), color: '#e07a3f' })));
	let spare = $derived(Object.keys(DO).filter((n) => !stack.some((s) => s.name === n)));
	const swap = (/** @type {number} */ i) => (stack = stack.map((s, k) => (k === i ? stack[i + 1] : k === i + 1 ? stack[i] : s)));
</script>

<div class="viz-body lab">
	<Stage3D {faces} zoom={92} yaw={24} pitch={26} />
	<div class="stack">
		<div class="base small">Your mesh: a short bar</div>
		{#each stack as s, i (s.name)}
			<div class="mod" class:off={!s.on}>
				<label><span><input type="checkbox" bind:checked={s.on} /> <b>{s.name}</b> <span class="muted small">{TIP[s.name]}</span></span></label>
				<button class="viz-btn quiet" disabled={i === 0} aria-label="Move {s.name} up" onclick={() => swap(i - 1)}>▲</button>
				<button class="viz-btn quiet" disabled={i === stack.length - 1} aria-label="Move {s.name} down" onclick={() => swap(i)}>▼</button>
				<button class="viz-btn quiet" aria-label="Remove {s.name}" onclick={() => (stack = stack.filter((q) => q !== s))}>✕</button>
			</div>
		{/each}
		<div class="viz-controls">{#each spare as n (n)}<button class="viz-btn" onclick={() => (stack = [...stack, { name: n, on: true }])}>+ {n}</button>{/each}</div>
	</div>
</div>

<style>
	.stack { display: grid; gap: 0.35rem; }
	.base { padding: 0.35rem 0.7rem; border: 1px dashed var(--line); border-radius: 8px; color: var(--muted); }
	.mod { display: flex; align-items: center; gap: 0.2rem; padding: 0.25rem 0.6rem; border: 1px solid var(--line); border-radius: 8px; background: var(--panel-2); }
	.mod label { flex: 1; }
	.off { opacity: 0.55; }
</style>
