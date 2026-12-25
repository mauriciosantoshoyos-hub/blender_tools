<!-- A progress ring with the percentage in the middle. -->
<script>
	/** @type {{ value: number, size?: number, hue?: number, label?: string }} */
	let { value, size = 56, hue = 220, label = '' } = $props();
	const r = 22;
	const c = 2 * Math.PI * r;
	let dash = $derived((Math.max(0, Math.min(100, value)) / 100) * c);
</script>

<svg width={size} height={size} viewBox="0 0 56 56" role="img" aria-label={label || `${value}% done`}>
	<circle cx="28" cy="28" r={r} fill="none" stroke="var(--panel-2)" stroke-width="6" />
	<circle
		cx="28" cy="28" r={r} fill="none" stroke="hsl({hue} 70% 52%)" stroke-width="6" stroke-linecap="round"
		stroke-dasharray="{dash} {c}" transform="rotate(-90 28 28)" style="transition: stroke-dasharray 0.5s"
	/>
	<text x="28" y="32.5" text-anchor="middle" font-size="13" font-weight="700" fill="var(--text)">{value}%</text>
</svg>
