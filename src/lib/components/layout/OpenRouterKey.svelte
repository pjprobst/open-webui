<script lang="ts">
	import Modal from '$lib/components/common/Modal.svelte';
	import { getBackendConfig, getModels } from '$lib/apis';
	import { WEBUI_API_BASE_URL } from '$lib/constants';
	import { config, models, showOpenRouterKey } from '$lib/stores';

	let key = '';
	let error = '';
	let saving = false;

	function close() {
		if (saving) return;
		key = '';
		error = '';
		showOpenRouterKey.set(false);
	}

	async function save() {
		if (saving || !key.trim()) return;
		error = '';
		saving = true;
		try {
			const response = await fetch(`${WEBUI_API_BASE_URL}/personal/openrouter-key`, {
				method: 'POST',
				headers: {
					'Content-Type': 'application/json',
					Authorization: `Bearer ${localStorage.token}`
				},
				body: JSON.stringify({ key: key.trim() })
			});
			if (!response.ok) {
				const { detail } = await response.json().catch(() => ({}));
				throw new Error(typeof detail === 'string' ? detail : 'Could not save the key.');
			}
			key = '';
			const backendConfig = await getBackendConfig(localStorage.token);
			config.set(backendConfig);
			models.set(await getModels(localStorage.token, false, true));
			showOpenRouterKey.set(false);
		} catch (cause) {
			error =
				cause instanceof Error ? cause.message : 'Saved the key, but could not refresh models.';
		} finally {
			saving = false;
		}
	}
</script>

<Modal show={$showOpenRouterKey} size="sm" ariaLabel="OpenRouter API key" onRequestClose={close}>
	<form on:submit|preventDefault={save} class="flex flex-col gap-3 p-5 text-sm">
		<label for="personal-openrouter-key" class="font-medium">OpenRouter API key</label>
		<input
			id="personal-openrouter-key"
			type="password"
			autocomplete="off"
			spellcheck="false"
			maxlength={512}
			bind:value={key}
			disabled={saving}
			required
			class="w-full rounded-lg border border-base-200 bg-transparent px-3 py-2 dark:border-base-750"
		/>
		{#if error}<p role="alert">{error}</p>{/if}
		<div class="flex justify-end gap-2">
			<button type="button" on:click={close} disabled={saving} class="rounded-lg px-3 py-1.5"
				>Cancel</button
			>
			<button
				type="submit"
				disabled={saving}
				class="rounded-lg bg-black px-3 py-1.5 text-white disabled:opacity-50 dark:bg-white dark:text-black"
			>
				{saving ? 'Saving…' : 'Save'}
			</button>
		</div>
	</form>
</Modal>
