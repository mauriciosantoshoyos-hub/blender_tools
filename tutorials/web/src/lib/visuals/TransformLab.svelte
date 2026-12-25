<!-- Moving, turning and scaling: which axes, and around which point. -->
<script>
	import Stage3D from './Stage3D.svelte';
	import Slider from './Slider.svelte';
	import Choice from './Choice.svelte';
	import { box, euler, add, mul, sub, mean, mapVerts } from './solid.js';
	/** @type {{ show?: 'transform' | 'orientation' | 'pivot' }} */
	let { show = 'transform' } = $props();
	let x = $state(1), z = $state(0.5), rz = $state(0), size = $state(1);
	let orient = $state('Global'), slide = $state(0.8);
	let pivot = $state('Median'), angle = $state(35);
	const cube = box(1);
	const COLORS = ['#e07a3f', '#4f86e0', '#4fae72'];
	const asFaces = (/** @type {import('./solid.js').Mesh} */ m, /** @type {string} */ color) => m.faces.map((f) => ({ p: f.map((i) => m.verts[i]), color }));

	let scene = $derived.by(() => {
		if (show === 'transform') {
			const m = mapVerts(cube, (p) => add(euler(mul(p, size), [0, 0, rz]), [x, 0, z]));
			const o = /** @type {import('./solid.js').V3} */ ([x, 0, z]);
			return { faces: asFaces(m, COLORS[0]), lines: [{ a: [0, 0, 0], b: o, color: '--muted', dash: [5, 5] }], dots: [{ p: o, color: '#ffb02e', text: 'origin', top: true }, { p: [0, 0, 0], color: '--muted', size: 3 }] };
		}
		if (show === 'orientation') {
			const tilt = /** @type {import('./solid.js').V3} */ ([0, 28, 24]);
			const local = euler([1, 0, 0], tilt), dir = /** @type {import('./solid.js').V3} */ (orient === 'Global' ? [1, 0, 0] : local);
			const c = add([-0.6, 0, 0.7], mul(dir, slide));
			const m = mapVerts(cube, (p) => add(euler(p, tilt), c));
			const ax = [[1, 0, 0], [0, 1, 0], [0, 0, 1]].map((v) => (orient === 'Global' ? v : euler(/** @type {any} */ (v), tilt)));
			return { faces: asFaces(m, COLORS[0]), lines: [...ax.map((v, i) => ({ a: c, b: add(c, mul(/** @type {any} */ (v), 1.35)), color: ['#e5484d', '#3fae5a', '#4a7df0'][i], width: 4, top: true })), { a: add([-0.6, 0, 0.7], mul(dir, -2)), b: add([-0.6, 0, 0.7], mul(dir, 3)), color: '#e5484d', dash: [6, 6], width: 1.5 }], dots: [] };
		}
		const spots = /** @type {import('./solid.js').V3[]} */ ([[-1.6, 0, 0.5], [0, 0.9, 0.5], [1.5, -0.6, 0.5]]);
		const cursor = /** @type {import('./solid.js').V3} */ ([-1.2, -1.8, 0]);
		const center = mean(spots), hub = { Median: center, Active: spots[2], Cursor: cursor }[pivot];
		const faces = spots.flatMap((s, i) => {
			const about = pivot === 'Individual' ? s : /** @type {any} */ (hub);
			return asFaces(mapVerts(cube, (p) => add(euler(sub(add(mul(p, 0.8), s), about), [0, 0, angle]), about)), COLORS[i]);
		});
		return { faces, lines: hub ? spots.map((s) => ({ a: hub, b: add(euler(sub(s, hub), [0, 0, angle]), hub), color: '--muted', dash: [4, 4], width: 1.2 })) : [], dots: [...(hub ? [{ p: hub, color: '#ffb02e', size: 6, text: 'pivot', top: true }] : []), { p: cursor, color: '#e5484d', size: 5, text: '3D cursor' }] };
	});
</script>

<div class="viz-body">
	<Stage3D {...scene} floor={4} axes zoom={78} target={[0.2, 0, 0.5]} pitch={30} />
	<div class="viz-controls">
		{#if show === 'transform'}
			<Slider label="Location X" min={-2.5} max={2.5} bind:value={x} unit="m" digits={2} />
			<Slider label="Location Z" min={0} max={2} bind:value={z} unit="m" digits={2} />
			<Slider label="Rotation Z" min={-180} max={180} step={1} bind:value={rz} unit="°" />
			<Slider label="Scale" min={0.3} max={2} bind:value={size} digits={2} />
		{:else if show === 'orientation'}
			<Choice options={['Global', 'Local']} bind:value={orient} />
			<Slider label="Move along X" min={-1} max={1.8} bind:value={slide} digits={2} />
		{:else}
			<Choice options={['Median', 'Individual', 'Active', 'Cursor']} bind:value={pivot} />
			<Slider label="Rotate Z" min={-180} max={180} step={1} bind:value={angle} unit="°" />
		{/if}
	</div>
</div>
