<script lang="ts">
	import { getContext, onMount } from 'svelte';
	const i18n: any = getContext('i18n');

	import { user } from '$lib/stores';

	import XMark from '$lib/components/icons/XMark.svelte';
	import Modal from '$lib/components/common/Modal.svelte';
	import { getOpenAIConfig } from '$lib/apis/openai';
	import Spinner from '$lib/components/common/Spinner.svelte';
	import ManageMultipleProviderModels from './Manage/ManageMultipleProviderModels.svelte';

	export let show = false;

	type ProviderConnection = {
		idx: number;
		url: string;
		provider: string;
		config: Record<string, any>;
	};
	const MANAGEMENT_PROVIDERS = new Set(['llama.cpp', 'lmstudio']);

	let selected: '' | 'provider' | null = null;
	let providerConnections: ProviderConnection[] = [];

	onMount(async () => {
		if ($user?.role === 'admin') {
			const openaiConfig = await getOpenAIConfig(localStorage.token);

			providerConnections = openaiConfig?.ENABLE_OPENAI_API
				? (openaiConfig.OPENAI_API_BASE_URLS ?? [])
						.map((url: string, idx: number) => ({
							idx,
							url,
							provider:
								(
									openaiConfig.OPENAI_API_CONFIGS?.[idx] ??
									openaiConfig.OPENAI_API_CONFIGS?.[String(idx)] ??
									openaiConfig.OPENAI_API_CONFIGS?.[url] ??
									{}
								)?.provider ?? '',
							config:
								openaiConfig.OPENAI_API_CONFIGS?.[idx] ??
								openaiConfig.OPENAI_API_CONFIGS?.[String(idx)] ??
								openaiConfig.OPENAI_API_CONFIGS?.[url] ??
								{}
						}))
						.filter((connection: ProviderConnection) =>
							MANAGEMENT_PROVIDERS.has(connection.provider)
						)
				: [];

			selected = providerConnections.length ? 'provider' : '';
		}
	});
</script>

<Modal
	ariaLabel={$i18n.t('Manage Models')}
	size="sm"
	bind:show
	className="bg-base-0 dark:bg-base-900 rounded-4xl"
>
	<div>
		<div class=" flex justify-between dark:text-base-100 px-4 pt-3 pb-1">
			<div class=" text-sm font-medium self-center">
				{$i18n.t('Manage Models')}
			</div>
			<button
				aria-label={$i18n.t('Close')}
				class="self-center rounded-lg py-1 text-base-500 transition hover:text-base-700 dark:text-base-400 dark:hover:text-base-200 px-0"
				on:click={() => {
					show = false;
				}}
			>
				<XMark className={'size-4'} />
			</button>
		</div>

		<div class="flex flex-col md:flex-row w-full px-3 pb-4 md:space-x-4 dark:text-base-200">
			<div class=" flex flex-col w-full sm:flex-row sm:justify-center sm:space-x-6">
				{#if selected === ''}
					<div class=" py-5 text-base-400 text-xs">
						<div>
							{$i18n.t('No inference engine with management support found')}
						</div>
					</div>
				{:else if selected !== null}
					<div class=" flex w-full flex-col">
						<div class=" px-1.5 py-1">
							{#if selected === 'provider'}
								<ManageMultipleProviderModels connections={providerConnections} />
							{/if}
						</div>
					</div>
				{:else}
					<div class=" py-5">
						<Spinner />
					</div>
				{/if}
			</div>
		</div>
	</div>
</Modal>
