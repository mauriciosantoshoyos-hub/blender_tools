<!-- One labelled slider with its live value. Every visual uses this so all
     controls look and behave the same. -->
<script>
	import { formatNumber } from '#lib/expr.js';

	/** @type {{ label: string, min: number, max: number, step?: number, value: number, unit?: string, digits?: number, format?: (v: number) => string }} */
	let { label, min, max, step = 0.01, value = $bindable(), unit = '', digits = 3, format } = $props();
	let shown = $derived(format ? format(value) : formatNumber(value, digits));
</script>

<label class="slider">
	<span class="slider-label">{label}</span>
	<input type="range" {min} {max} {step} bind:value />
	<output>{shown}{unit ? ' ' + unit : ''}</output>
</label>
