<!-- Core file. -->
<script>
	import { api } from '#lib/api.js';
	import Form from '#lib/Form.svelte';
	import { session } from '#lib/session.svelte.js';

	let users = $state([]);
	let username = $state('');
	let email = $state('');
	let is_admin = $state(false);
	let message = $state('');
	let error = $state('');

	async function load() {
		users = (await api('GET', '/api/admin/users')).users;
	}
	load().catch((e) => (error = e.message));

	async function add() {
		const res = await api('POST', '/api/admin/users', { username, email, is_admin });
		message = res.mail_sent ? `Invitation sent to ${email}.` : 'User added, but the mail failed. Use "Send link" to retry.';
		username = email = '';
		is_admin = false;
		await load();
	}

	async function run(text, method, path, body) {
		message = error = '';
		try {
			await api(method, path, body);
			message = text;
			await load();
		} catch (e) {
			error = e.message;
		}
	}
</script>

<h1>Users</h1>
{#if message}<p role="status">{message}</p>{/if}
{#if error}<p class="error" role="alert">{error}</p>{/if}
<ul class="list">
	{#each users as u (u.id)}
		{@const path = `/api/admin/users/${u.id}`}
		<li>
			<span>{u.username} <span class="muted">{u.email}{u.is_admin ? ', admin' : ''}{u.disabled ? ', disabled' : ''}</span></span>
			<button class="quiet" onclick={() => run('Link sent.', 'POST', path + '/reset')}>Send link</button>
			{#if u.id !== session.user.id}
				<button class="quiet" onclick={() => run('Saved.', 'PATCH', path, { is_admin: !u.is_admin })}>{u.is_admin ? 'Remove admin' : 'Make admin'}</button>
				<button class="quiet" onclick={() => run('Saved.', 'PATCH', path, { disabled: !u.disabled })}>{u.disabled ? 'Enable' : 'Disable'}</button>
				<button class="quiet" onclick={() => confirm(`Delete ${u.username} and all their data?`) && run('Deleted.', 'DELETE', path)}>Delete</button>
			{/if}
		</li>
	{/each}
</ul>

<h2>Add a user</h2>
<Form onsubmit={add} button="Send invitation">
	<label>Username <input bind:value={username} autocapitalize="none" required /></label>
	<label>Email <input type="email" bind:value={email} required /></label>
	<label class="check"><input type="checkbox" bind:checked={is_admin} /> Admin</label>
</Form>
