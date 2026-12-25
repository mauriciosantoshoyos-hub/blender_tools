<!-- Core file. -->
<script>
	import { api } from '#lib/api.js';
	import Form from '#lib/Form.svelte';

	const token = location.hash.slice(1);
	let password = $state('');
	let done = $state(false);

	async function submit() {
		await api('POST', '/api/password/reset', { token, password });
		done = true;
	}
</script>

<h1>Set your password</h1>
{#if done}
	<p>Your password is set. <a href="/login">Sign in</a></p>
{:else if !token}
	<p>This link is incomplete. <a href="/forgot">Ask for a new one</a></p>
{:else}
	<Form onsubmit={submit} button="Save password">
		<label>New password, at least 12 characters
			<input type="password" bind:value={password} autocomplete="new-password" minlength="12" required />
		</label>
	</Form>
{/if}
