<!-- Core file, changed for this app: lessons are open to everyone with no
     account (spec: Progress), so only the account and admin pages send a
     signed-out visitor to sign in. The header adds the theme and text-size
     controls. See README, "Core". -->
<script>
	import '../app.css';
	import { goto } from '$app/navigation';
	import { page } from '$app/state';
	import { api } from '#lib/api.js';
	import { nav, title } from '#lib/app.js';
	import { session } from '#lib/session.svelte.js';
	import { prefs, setTheme, changeFont } from '#lib/prefs.svelte.js';

	let { children } = $props();
	const needsSignIn = ['/account', '/admin', '/settings'];
	let locked = $derived(needsSignIn.includes(page.url.pathname));
	let here = $derived('/' + (page.url.pathname.split('/')[1] ?? ''));

	async function load() {
		session.offline = false;
		try {
			session.user = (await api('GET', '/api/me')).user;
		} catch {
			session.offline = true;
		}
	}
	load();

	// Hiding pages here is for convenience. The server checks every request.
	$effect(() => {
		if (session.user === null && locked) goto('/login', { replaceState: true });
	});

	async function signOut() {
		await api('POST', '/api/logout').catch(() => {});
		location.assign('/');
	}
</script>

<svelte:head><title>{title}</title></svelte:head>

<header>
	<a class="brand" href="/">{title}</a>
	<nav>
		{#each nav as l (l.href)}
			<a href={l.href} aria-current={here === l.href || (l.href === '/' && here === '/learn') ? 'page' : undefined}>{l.label}</a>
		{/each}
	</nav>
	<div class="tools">
		<button onclick={() => changeFont(-1)} title="Smaller text" aria-label="Smaller text">A−</button>
		<button onclick={() => changeFont(1)} title="Bigger text" aria-label="Bigger text">A+</button>
		{#if prefs.font !== 16}<button onclick={() => changeFont(0)} title="Reset text size" class="small">reset</button>{/if}
		<select aria-label="Colour theme" value={prefs.theme} onchange={(e) => setTheme(e.currentTarget.value)}>
			<option value="auto">Auto</option>
			<option value="light">Light</option>
			<option value="dark">Dark</option>
		</select>
		{#if session.user}
			{#if session.user.is_admin}<a href="/settings">Settings</a><a href="/admin">Users</a>{/if}
			<a href="/account">Account</a>
			<button onclick={signOut}>Sign out</button>
		{:else if session.user === null}
			<a href="/login">Sign in</a>
		{/if}
	</div>
</header>

<main>
	{#if !locked || session.user}
		{@render children()}
	{:else if session.offline}
		<h1>You are offline</h1>
		<p>Connect to the internet and try again.</p>
		<button onclick={load}>Try again</button>
	{/if}
</main>
