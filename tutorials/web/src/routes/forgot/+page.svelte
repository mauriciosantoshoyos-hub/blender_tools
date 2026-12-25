<!-- Core file. -->
<script>
	import { api } from '#lib/api.js';
	import Form from '#lib/Form.svelte';

	let email = $state('');
	let sent = $state(false);

	async function submit() {
		await api('POST', '/api/password/forgot', { email });
		sent = true;
	}
</script>

<h1>Reset your password</h1>
{#if sent}
	<p>If {email} has an account, a link is on its way. It works for 2 hours.</p>
{:else}
	<Form onsubmit={submit} button="Send link">
		<label>Email <input type="email" bind:value={email} autocomplete="email" required /></label>
	</Form>
{/if}
<p><a href="/login">Back to sign in</a></p>
