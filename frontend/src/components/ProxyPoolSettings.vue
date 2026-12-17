<template>
  <section class="settings-card-pro proxy-auto-card">
    <header class="settings-card-header-pro">
      <div>
        <div class="proxy-title-row">
          <h2 class="settings-card-title-pro">{{ $t('ui.auto_public_proxy_list') }}</h2>
          <span class="proxy-experimental-badge">
            <FlaskConical :size="13" aria-hidden="true" />
            <span>{{ $t('ui.experimental') }}</span>
          </span>
        </div>
        <p class="settings-card-sub-pro">
          {{ $t('ui.the_list_refreshes_at_startup_only_proxies_that') }}
        </p>
      </div>
    </header>
    <div class="proxy-auto-content">
      <div class="proxy-experimental-notice" role="note">
        <FlaskConical :size="16" aria-hidden="true" />
        <span>{{ $t('ui.public_proxy_list_experimental_notice') }}</span>
      </div>
      <label class="proxy-auto-toggle">
        <input
          type="checkbox"
          :checked="pool?.automatic || false"
          :disabled="busy || !pool"
          @change="setAutomatic"
        />
        <span
          ><strong>{{ $t('ui.automatically_rotate_proxies_for_geographic_bloc') }}</strong
          ><small>{{ $t('ui.only_when_the_source_reports_a_country_or_region') }}</small></span
        >
      </label>
      <p class="proxy-help">
        {{ $t('ui.public_proxies_may_be_slow_or_rejected_by_a_webs') }}
      </p>
      <div class="proxy-toolbar">
        <button
          class="btn btn-secondary"
          :disabled="busy || pool?.refreshing || pool?.checking"
          @click="perform(api.refreshProxyPool)"
        >
          {{ $t('ui.refresh_lists') }}
        </button>
        <button
          class="btn btn-secondary"
          :disabled="busy || !pool?.total || pool?.refreshing || pool?.checking"
          @click="perform(api.checkProxyPool)"
        >
          {{ $t('ui.test_a_sample') }}
        </button>
        <label class="btn btn-secondary proxy-import" :class="{ disabled: busy }"
          >{{ $t('ui.import_json')
          }}<input
            type="file"
            accept="application/json,.json"
            :disabled="busy"
            @change="importFile"
        /></label>
        <button
          v-if="pool?.importedCount"
          class="btn btn-secondary"
          :disabled="busy"
          @click="perform(api.clearImportedProxies)"
        >
          {{ $t('ui.remove_imported_list') }}
        </button>
      </div>
      <p v-if="busy || pool?.refreshing || pool?.checking" role="status">
        {{ $t('ui.refreshing_or_testing') }}
      </p>
      <p v-if="error" class="proxy-error" role="alert">{{ tx(error) }}</p>
      <p v-if="notice" role="status">{{ tx(notice) }}</p>
      <p v-if="pool" class="proxy-summary">
        <strong>{{ pool.healthy }} {{ $t('ui.available_https_proxies') }}</strong> ·
        {{ pool.total }} {{ $t('ui.addresses_in_the_catalog')
        }}<span v-if="pool.lastRefresh">
          · {{ $t('ui.updated') }} {{ new Date(pool.lastRefresh * 1000).toLocaleString() }}</span
        >
      </p>
      <ul class="proxy-providers">
        <li v-for="provider in pool?.providers" :key="provider.id">
          <a :href="provider.website" target="_blank" rel="noopener noreferrer">{{
            provider.name
          }}</a>
          <span
            >{{ provider.count || 0 }} {{ $t('ui.addresses') }} ·
            {{
              provider.status === 'ok'
                ? $t('ui.list_refreshed')
                : provider.status === 'error'
                  ? $t('ui.provider_unavailable')
                  : $t('ui.pending')
            }}</span
          >
          <small v-if="provider.error">{{ tx(provider.error) }}</small>
        </li>
      </ul>
      <details>
        <summary>{{ $t('ui.json_file_format') }}</summary>
        <p>
          {{ $t('ui.an_array_of_proxy_urls_or_an_object_with_a_proxi') }}
        </p>
      </details>
      <details v-if="pool?.entries.length" class="proxy-catalogue">
        <summary>{{ $t('ui.show_proxy_addresses') }}</summary>
        <div class="proxy-list" role="list" :aria-label="$t('ui.proxy_catalog')">
          <div v-for="entry in pool.entries" :key="entry.url" class="proxy-entry" role="listitem">
            <code>{{ entry.url }}</code
            ><span>{{ entry.country || '—' }} · {{ entry.provider }}</span>
            <span :class="{ 'proxy-available': entry.usable }"
              >{{
                entry.usable
                  ? $t('ui.available')
                  : entry.status === 'ok'
                    ? $t('ui.test_expired')
                    : entry.status === 'failed'
                      ? $t('ui.test_failed')
                      : $t('ui.untested')
              }}<template v-if="entry.usable"> · {{ entry.latencyMs }} ms</template></span
            >
          </div>
        </div>
        <small v-if="pool && pool.total > pool.entries.length">{{
          $t('ui.the_first_100_addresses_are_shown_with_available')
        }}</small>
      </details>
      <p v-if="pool && !pool.total">
        {{ $t('ui.no_list_available_refresh_the_providers_or_impor') }}
      </p>
    </div>
  </section>
</template>
<script setup lang="ts">
import { FlaskConical } from 'lucide-vue-next'
import { ref, watch, onUnmounted } from 'vue'
import { api, type ProxyPoolSnapshot } from '@/api/client'
import { tx } from '@/utils/locale'
const props = defineProps<{ active: boolean }>()
const pool = ref<ProxyPoolSnapshot | null>(null)
const busy = ref(false),
  error = ref(''),
  notice = ref('')
let timer: ReturnType<typeof setTimeout> | undefined
let disposed = false
async function load() {
  try {
    pool.value = await api.getProxyPool()
  } catch (exc) {
    error.value = exc instanceof Error ? exc.message : 'Catalogue indisponible.'
  }
  if (!disposed && props.active && (pool.value?.refreshing || pool.value?.checking))
    timer = setTimeout(load, 2500)
}
watch(
  () => props.active,
  (active) => {
    clearTimeout(timer)
    if (active) void load()
  },
  { immediate: true },
)
onUnmounted(() => {
  disposed = true
  clearTimeout(timer)
})
async function perform(action: () => Promise<ProxyPoolSnapshot>) {
  if (busy.value) return
  busy.value = true
  error.value = ''
  notice.value = ''
  try {
    pool.value = await action()
  } catch (exc) {
    error.value = exc instanceof Error ? exc.message : 'Action impossible.'
  } finally {
    busy.value = false
  }
}
async function setAutomatic(event: Event) {
  const enabled = (event.target as HTMLInputElement).checked
  await perform(() => api.saveProxyPool(enabled))
  ;(event.target as HTMLInputElement).checked = pool.value?.automatic || false
}
async function importFile(event: Event) {
  const input = event.target as HTMLInputElement,
    file = input.files?.[0]
  if (!file || busy.value) return
  busy.value = true
  error.value = ''
  notice.value = ''
  try {
    if (file.size > 1024 * 1024) throw new Error('Le fichier JSON dépasse 1 Mo')
    let data: unknown
    try {
      data = JSON.parse(await file.text())
    } catch {
      throw new Error('Fichier JSON invalide.')
    }
    const result = await api.importProxyPool(data)
    pool.value = result.pool
    notice.value = `${result.imported} proxys importés. Testez un échantillon avant de les utiliser.`
  } catch (exc) {
    error.value = exc instanceof Error ? exc.message : 'Import impossible.'
  } finally {
    busy.value = false
    input.value = ''
  }
}
</script>
<style scoped>
.proxy-auto-card {
  margin-bottom: 24px;
}
.proxy-title-row {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px 10px;
}
.proxy-experimental-badge {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 3px 10px;
  border-radius: 999px;
  font-size: 0.72rem;
  font-weight: 700;
  letter-spacing: 0.03em;
  text-transform: uppercase;
  background: rgba(245, 158, 11, 0.14);
  color: #f59e0b;
  border: 1px solid rgba(245, 158, 11, 0.35);
}
:global(html[data-theme='light']) .proxy-experimental-badge {
  color: #b45309;
  background: rgba(217, 119, 6, 0.12);
  border-color: rgba(217, 119, 6, 0.35);
}
.proxy-experimental-notice {
  display: flex;
  align-items: flex-start;
  gap: 10px;
  padding: 12px 14px;
  border-radius: 10px;
  background: rgba(245, 158, 11, 0.08);
  border: 1px solid rgba(245, 158, 11, 0.28);
  color: var(--text);
  font-size: 0.875rem;
  line-height: 1.5;
}
.proxy-experimental-notice svg {
  flex-shrink: 0;
  margin-top: 2px;
  color: #f59e0b;
}
:global(html[data-theme='light']) .proxy-experimental-notice svg {
  color: #b45309;
}
.proxy-auto-content {
  padding: 0 24px 24px;
  display: grid;
  gap: 16px;
  min-width: 0;
}
.proxy-auto-content p {
  margin: 0;
}
.proxy-catalogue summary {
  cursor: pointer;
}
.proxy-catalogue .proxy-list {
  margin-top: 10px;
}
.proxy-auto-toggle {
  display: flex;
  gap: 12px;
  align-items: flex-start;
  cursor: pointer;
}
.proxy-auto-toggle input {
  margin-top: 4px;
  width: 20px;
  height: 20px;
  flex-shrink: 0;
  accent-color: var(--accent);
}
.proxy-auto-toggle small {
  display: block;
  color: var(--muted);
  margin-top: 5px;
  line-height: 1.5;
}
.proxy-help,
.proxy-summary,
details {
  color: var(--muted);
  line-height: 1.5;
}
.proxy-toolbar {
  display: flex;
  gap: 10px;
  flex-wrap: wrap;
}
.proxy-import {
  position: relative;
  overflow: hidden;
  cursor: pointer;
}
.proxy-import input {
  position: absolute;
  inset: 0;
  width: 100%;
  opacity: 0;
  cursor: pointer;
}
.proxy-import.disabled {
  opacity: 0.5;
}
.proxy-providers {
  list-style: none;
  margin: 0;
  padding: 0;
  display: grid;
  gap: 10px;
}
.proxy-providers li {
  border: 1px solid var(--border);
  border-radius: 10px;
  padding: 12px;
  display: flex;
  gap: 10px;
  flex-wrap: wrap;
}
.proxy-providers small {
  width: 100%;
}
.proxy-providers a {
  font-weight: 600;
}
.proxy-list {
  max-height: 350px;
  overflow: auto;
  border: 1px solid var(--border);
  border-radius: 10px;
}
.proxy-entry {
  padding: 12px;
  border-bottom: 1px solid var(--border);
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  gap: 6px;
  font-size: 0.85rem;
}
.proxy-entry code {
  overflow-wrap: anywhere;
  grid-column: 1/-1;
}
.proxy-entry span {
  overflow-wrap: anywhere;
}
.proxy-available {
  color: var(--green);
}
.proxy-error {
  color: var(--red);
}
@media (max-width: 480px) {
  .proxy-auto-content {
    padding: 0 16px 16px;
  }
  .proxy-entry {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
