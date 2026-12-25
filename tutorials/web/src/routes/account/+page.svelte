<!-- Core file. -->
<script>
	import { api } from '#lib/api.js';
	import Form from '#lib/Form.svelte';
	import { session } from '#lib/session.svelte.js';

	let current = $state('');
	let password = $state('');
	let done = $state(false);

	async function submit() {
		done = false;
		await api('POST', '/api/password/change', { current, password });
		current = password = '';
		done = true;
	}
</script>

<h1>Account</h1>
<p>{session.user.username}, {session.user.email}</p>
<Form onsubmit={submit} button="Change password">
	<label>Current password <input type="password" bind:value={current} autocomplete="current-password" required /></label>
	<label>New password, at least 12 characters
		<input type="password" bind:value={password} autocomplete="new-password" minlength="12" required />
	</label>
</Form>
{#if done}<p role="status">Password changed. Your other devices are signed out.</p>{/if}
