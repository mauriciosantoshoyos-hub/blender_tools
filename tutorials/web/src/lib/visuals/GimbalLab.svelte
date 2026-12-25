<!-- Euler angles are three rings inside each other. Line two up and a direction is lost. -->
<script>
	import Stage3D from './Stage3D.svelte';
	import Slider from './Slider.svelte';
	import { turn, box, mapVerts, add } from './solid.js';
	/** @typedef {import('./solid.js').V3} V3 */
	let x = $state(20), y = $state(30), z = $state(0);
	/** @param {'x'|'y'|'z'} axis @param {number} r @param {(p: V3) => V3} f @param {string} color */
	const ring = (axis, r, f, color) => Array.from({ length: 40 }, (_, i) => {
		const at = (/** @type {number} */ k) => { const a = (k / 40) * 2 * Math.PI, c = r * Math.cos(a), s = r * Math.sin(a); return f(axis === 'x' ? [0, c, s] : axis === 'y' ? [c, 0, s] : [c, s, 0]); };
		return { a: at(i), b: at(i + 1), color, width: 4 };
	});
	/** @type {(p: V3) => V3} */ const inZ = (p) => turn(p, 'z', z);
	/** @type {(p: V3) => V3} */ const inY = (p) => inZ(turn(p, 'y', y));
	/** @type {(p: V3) => V3} */ const inX = (p) => inY(turn(p, 'x', x));
	let lines = $derived([...ring('z', 1.75, inZ, '#4a7df0'), ...ring('y', 1.5, inY, '#3fae5a'), ...ring('x', 1.25, inX, '#e5484d')]);
	const plane = [box(1.7, 0.3, 0.26), mapVerts(box(0.45, 1.7, 0.08), (p) => add(p, [0.1, 0, 0])), mapVerts(box(0.3, 0.6, 0.06), (p) => add(p, [-0.7, 0, 0.05])), mapVerts(box(0.3, 0.06, 0.4), (p) => add(p, [-0.7, 0, 0.25]))];
	let faces = $derived(plane.flatMap((m) => m.faces.map((f) => ({ p: f.map((i) => inX(m.verts[i])), color: '#e8ecf4' }))));
	let locked = $derived(Math.abs(Math.abs(y) - 90) < 8);
</script>

<div class="viz-body">
	<Stage3D {faces} {lines} zoom={78} yaw={28} pitch={22} />
	<div class="viz-controls">
		<Slider label="X (red, inside)" min={-180} max={180} step={1} bind:value={x} unit="°" />
		<Slider label="Y (green, middle)" min={-90} max={90} step={1} bind:value={y} unit="°" />
		<Slider label="Z (blue, outside)" min={-180} max={180} step={1} bind:value={z} unit="°" />
		<button class="viz-btn" onclick={() => (y = 90)}>Lock it</button>
	</div>
	<p class="small" style="margin: 0; min-height: 2.6em">{locked ? 'Locked: red and blue now turn the plane the same way. One direction can’t be reached.' : 'Each ring turns the plane its own way.'}</p>
</div>
