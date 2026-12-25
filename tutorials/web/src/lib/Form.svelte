<!-- Core file. A form that blocks double submits and shows errors. -->
<script>
	let { onsubmit, button, children } = $props();
	let busy = $state(false);
	let error = $state('');

	async function submit(event) {
		event.preventDefault();
		busy = true;
		error = '';
		try {
			await onsubmit();
		} catch (e) {
			error = e.message;
		} finally {
			busy = false;
		}
	}
</script>

<form onsubmit={submit}>
	{@render children()}
	{#if error}<p class="error" role="alert">{error}</p>{/if}
	<button disabled={busy}>{busy ? 'Please wait…' : button}</button>
</form>
