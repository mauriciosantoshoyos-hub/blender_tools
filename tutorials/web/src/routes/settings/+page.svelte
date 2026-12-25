<!-- Admin settings: the model that Ask uses. The key is stored on the server
     and never shown again. -->
<script>
	import { api } from '#lib/api.js';
	import Form from '#lib/Form.svelte';
	import { session } from '#lib/session.svelte.js';

	let provider = $state('anthropic');
	let model = $state('');
	let baseUrl = $state('');
	let apiKey = $state('');
	let keySet = $state(false);
	let fromEnv = $state(false);
	let saved = $state('');
	let loadError = $state('');

	async function load() {
		try {
			const s = await api('GET', '/api/settings/ask');
			provider = s.provider || 'anthropic';
			model = s.model;
			baseUrl = s.base_url;
			keySet = s.key_set;
			fromEnv = s.from_env;
		} catch (e) {
			loadError = /** @type {Error} */ (e).message;
		}
	}
	$effect(() => {
		if (session.user?.is_admin) load();
	});

	async function save() {
		/** @type {Record<string, string>} */
		const body = { provider, model, base_url: baseUrl };
		if (apiKey) body.api_key = apiKey;
		const s = await api('PUT', '/api/settings/ask', body);
		keySet = s.key_set;
		apiKey = '';
		saved = 'Saved.';
	}
	async function clearKey() {
		const s = await api('PUT', '/api/settings/ask', { provider, model, base_url: baseUrl, api_key: '' });
		keySet = s.key_set;
		saved = 'Key removed.';
	}
</script>

<div style="max-width: 36rem">
	<h1>Settings</h1>
	{#if !session.user?.is_admin}
		<p>Only an admin can change settings.</p>
	{:else}
		<h2>Ask</h2>
		<p class="muted small">
			Choose the model that answers questions. Anthropic uses Claude; “OpenAI-compatible” works with OpenAI and with local
			servers such as llama.cpp, Ollama or vLLM (set the base URL, e.g. http://localhost:11434/v1).
		</p>
		{#if loadError}<p class="error">{loadError}</p>{/if}
		{#if fromEnv}<p class="callout small">Some values come from ASK_* environment variables and override what is saved here.</p>{/if}
		<Form onsubmit={save} button="Save">
			<label>Provider
				<select bind:value={provider}>
					<option value="anthropic">Anthropic (Claude)</option>
					<option value="openai">OpenAI-compatible</option>
				</select>
			</label>
			<label>Model <input bind:value={model} placeholder={provider === 'anthropic' ? 'blank = the default Claude model' : 'e.g. llama3.1'} /></label>
			{#if provider === 'openai'}
				<label>Base URL <input bind:value={baseUrl} placeholder="https://api.openai.com/v1" /></label>
			{/if}
			<label>API key
				<input type="password" bind:value={apiKey} autocomplete="off" placeholder={keySet ? 'A key is saved. Type to replace it.' : 'Paste your key'} />
			</label>
		</Form>
		{#if keySet}<p><button class="quiet small" onclick={clearKey}>Remove the saved key</button></p>{/if}
		{#if saved}<p class="small" style="color: var(--ok)">{saved}</p>{/if}
	{/if}
</div>
