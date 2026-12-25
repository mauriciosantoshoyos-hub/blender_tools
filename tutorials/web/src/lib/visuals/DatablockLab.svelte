<!-- Objects are users of data. Copy them both ways and watch the user counts. -->
<script>
	/** @typedef {{ objects: { id: number, mesh: number }[], meshes: { id: number, material: number, color: number, fake: boolean }[], next: number, said: string }} State */
	/** @type {State} */
	const START = { objects: [{ id: 1, mesh: 1 }], meshes: [{ id: 1, material: 1, color: 0, fake: false }], next: 2, said: 'One object, showing one mesh.' };
	let s = $state.raw(START);
	let picked = $state(1);
	const HUES = ['#e07a3f', '#4f86e0', '#4fae72', '#b06ad0', '#d0a53a'];
	const users = (/** @type {number} */ m) => s.objects.filter((o) => o.mesh === m).length + (s.meshes.find((x) => x.id === m)?.fake ? 1 : 0);
	let current = $derived(s.objects.find((o) => o.id === picked) ?? s.objects[0]);
	const linked = () => {
		if (!current || s.objects.length > 5) return;
		s = { ...s, objects: [...s.objects, { id: s.next, mesh: current.mesh }], next: s.next + 1, said: 'Linked copy: a new object, but it uses the same mesh.' };
	};
	const full = () => {
		if (!current || s.objects.length > 5 || s.meshes.length > 4) return;
		const old = /** @type {State['meshes'][0]} */ (s.meshes.find((m) => m.id === current.mesh));
		s = { ...s, objects: [...s.objects, { id: s.next, mesh: s.next }], meshes: [...s.meshes, { ...old, id: s.next, fake: false }], next: s.next + 1, said: 'Full copy: a new object with its own mesh.' };
	};
	const edit = () => {
		if (!current) return;
		s = { ...s, meshes: s.meshes.map((m) => (m.id === current.mesh ? { ...m, color: (m.color + 1) % 5 } : m)), said: `Edited mesh ${current.mesh}. Every object using it changed.` };
	};
	const drop = () => {
		if (!current) return;
		s = { ...s, objects: s.objects.filter((o) => o !== current), said: 'The object is gone. Its mesh is still in the file, even with 0 users.' };
	};
	const fake = (/** @type {number} */ id) => (s = { ...s, meshes: s.meshes.map((m) => (m.id === id ? { ...m, fake: !m.fake } : m)), said: 'A fake user is a promise to keep this, even if nothing uses it.' });
	const reload = () => {
		const kept = s.meshes.filter((m) => users(m.id) > 0);
		s = { ...s, meshes: kept, said: kept.length < s.meshes.length ? 'Saved and reopened: data with 0 users was dropped.' : 'Saved and reopened: everything had a user, so nothing was lost.' };
	};
	const x = (/** @type {number} */ i, /** @type {number} */ n) => 300 + (i - (n - 1) / 2) * 96;
</script>

<div class="viz-body">
	<svg class="viz-svg" viewBox="0 0 600 220" role="group" aria-label="Objects and the meshes they use">
		<text class="svg-muted" x="6" y="22">Objects (where)</text><text class="svg-muted" x="6" y="140">Meshes (what)</text>
		{#each s.objects as o, i (o.id)}
			{@const j = s.meshes.findIndex((m) => m.id === o.mesh)}
			<line x1={x(i, s.objects.length)} y1="88" x2={x(j, s.meshes.length)} y2="140" stroke={o === current ? 'var(--accent)' : 'var(--axis)'} stroke-width={o === current ? 3 : 1.5} />
		{/each}
		{#each s.objects as o, i (o.id)}
			{@const m = s.meshes.find((q) => q.id === o.mesh)}
			<g role="button" tabindex="0" aria-label="Object {o.id}" style="cursor: pointer" onclick={() => (picked = o.id)} onkeydown={(e) => e.key === 'Enter' && (picked = o.id)}>
				<rect x={x(i, s.objects.length) - 36} y="32" width="72" height="56" rx="8" fill="var(--panel-2)" stroke={o === current ? 'var(--accent)' : 'var(--line)'} stroke-width={o === current ? 3 : 1} />
				<rect x={x(i, s.objects.length) - 11} y="38" width="22" height="22" rx="4" fill={HUES[m?.color ?? 0]} />
				<text x={x(i, s.objects.length)} y="80" text-anchor="middle" font-size="12">Cube.{String(o.id).padStart(3, '0')}</text>
			</g>
		{/each}
		{#each s.meshes as m, i (m.id)}
			<rect x={x(i, s.meshes.length) - 40} y="140" width="80" height="60" rx="8" fill={HUES[m.color]} fill-opacity="0.22" stroke={HUES[m.color]} stroke-width="2" stroke-dasharray={users(m.id) ? 'none' : '5 4'} />
			<text x={x(i, s.meshes.length)} y="160" text-anchor="middle" font-size="12" font-weight="700">Mesh {m.id}</text>
			<text x={x(i, s.meshes.length)} y="177" text-anchor="middle" font-size="11.5">{users(m.id)} user{users(m.id) === 1 ? '' : 's'}{m.fake ? ' (F)' : ''}</text>
			<g role="button" tabindex="0" aria-label="Fake user for mesh {m.id}" style="cursor: pointer" onclick={() => fake(m.id)} onkeydown={(e) => e.key === 'Enter' && fake(m.id)}><text x={x(i, s.meshes.length)} y="194" text-anchor="middle" font-size="11">{m.fake ? '🛡 kept' : '🛡 keep'}</text></g>
		{/each}
	</svg>
	<div class="viz-controls">
		<button class="viz-btn" onclick={full}>Duplicate (Shift D)</button>
		<button class="viz-btn" onclick={linked}>Duplicate Linked (Alt D)</button>
		<button class="viz-btn" onclick={edit}>Edit its mesh</button>
		<button class="viz-btn" onclick={drop} disabled={!s.objects.length}>Delete object</button>
		<button class="viz-btn" onclick={reload}>Save and reopen</button>
		<button class="viz-btn" onclick={() => ((s = START), (picked = 1))}>Reset</button>
	</div>
	<p class="small" style="margin: 0" aria-live="polite">{s.said}</p>
</div>
