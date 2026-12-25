<!-- Core file. -->
<script>
	import { goto } from '$app/navigation';
	import { api } from '#lib/api.js';
	import Form from '#lib/Form.svelte';
	import { session } from '#lib/session.svelte.js';

	let login = $state('');
	let password = $state('');

	async function submit() {
		session.user = (await api('POST', '/api/login', { login, password })).user;
		await goto('/', { replaceState: true });
	}
</script>

<h1>Sign in</h1>
<Form onsubmit={submit} button="Sign in">
	<label>Username or email <input bind:value={login} autocomplete="username" autocapitalize="none" required /></label>
	<label>Password <input type="password" bind:value={password} autocomplete="current-password" required /></label>
</Form>
<p><a href="/forgot">Forgot your password?</a></p>
