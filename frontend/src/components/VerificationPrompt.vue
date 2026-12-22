<template>
  <section
    v-if="challenges.length"
    class="verification-prompt"
    :aria-label="$t('ui.website_access_blocked')"
  >
    <strong>{{ $t('ui.the_website_requires_verification_or_has_blocked') }}</strong>
    <p>
      {{ $t('ui.open_the_website_complete_verification_if_offere') }}
    </p>
    <div v-for="challenge in unique" :key="challenge.domain" class="verification-actions">
      <template v-if="verification.job?.domain === challenge.domain">
        <p class="verification-pending-hint">
          {{ $t('ui.verification_window_open_close_it_or_click_i_hav') }}
        </p>
        <button
          class="btn btn-primary"
          :disabled="verification.busy"
          @click="verification.complete"
        >
          {{ $t('ui.i_have_completed_verification') }}
        </button>
        <button
          class="btn btn-secondary"
          :disabled="verification.busy"
          @click="verification.cancel"
        >
          {{ $t('ui.close_window') }}
        </button>
      </template>
      <template v-else>
        <button
          v-if="verification.preferredMode(challenge.domain) || verification.isRefreshing"
          class="btn btn-primary"
          :disabled="verification.busy || !!verification.job"
          @click="
            verification.start(
              challenge.domain,
              verification.preferredMode(challenge.domain) || 'auto',
            )
          "
        >
          {{ tx(primaryLabel(challenge.domain)) }}
        </button>
        <button
          class="btn btn-secondary"
          :disabled="verification.busy"
          @click="verification.retry(challenge.domain)"
        >
          {{ $t('ui.i_m_back_retry') }}
        </button>
        <a
          v-if="!verification.preferredMode(challenge.domain) && !verification.isRefreshing"
          class="verification-site-link"
          :href="siteUrl(challenge)"
          target="_blank"
          rel="noopener noreferrer"
          >{{ $t('ui.open_in_a_new_tab')
          }}<template v-if="currentBrowser.name"> ({{ currentBrowser.name }})</template> :
          {{ siteUrl(challenge) }}</a
        >
        <details class="managed-verification">
          <summary>{{ $t('ui.available_verification_methods') }}</summary>
          <div class="verification-actions">
            <template
              v-for="mode in verification.modes(challenge.domain).filter((m) => m.id !== 'manual')"
              :key="mode.id"
            >
              <div class="verification-mode">
                <strong>{{
                  mode.id === 'browser'
                    ? $t('ui.browser_installed_on_the_server')
                    : $t('ui.in_app_webview')
                }}</strong>
                <span v-if="!mode.available">{{ tx(modeReason(mode.reason)) }}</span>
                <template v-else>
                  <select
                    v-if="mode.id === 'browser'"
                    v-model="verification.browser"
                    :aria-label="$t('ui.installed_browser_for_verification')"
                  >
                    <option
                      v-for="item in verification.browsers"
                      :key="item.name"
                      :value="item.name"
                    >
                      {{ item.name }}
                    </option>
                  </select>
                  <button
                    class="btn btn-secondary"
                    :disabled="verification.busy || !!verification.job"
                    @click="
                      verification.start(
                        challenge.domain,
                        mode.id === 'webview' ? 'webview' : 'browser',
                      )
                    "
                  >
                    {{
                      mode.headless
                        ? $t('ui.start_headless_verification')
                        : mode.id === 'webview'
                          ? $t('ui.verify_in_webview')
                          : $t('ui.open_verification_window')
                    }}
                  </button>
                </template>
              </div>
            </template>
            <div
              v-if="verification.cookieImportEnabled"
              class="verification-mode"
              data-testid="verification-browser-cookie-import"
            >
              <strong>{{ $t('ui.import_from_installed_browser') }}</strong>
              <div class="verification-cookie-import-row">
                <select
                  v-if="verification.cookieImportChoices.length"
                  v-model="verification.cookieImportBrowser"
                  :aria-label="$t('ui.cookie_source_browser')"
                  data-testid="verification-cookie-browser-select"
                >
                  <option
                    v-for="item in verification.cookieImportChoices"
                    :key="item.value"
                    :value="item.value"
                  >
                    {{ item.label }}
                  </option>
                </select>
                <button
                  v-if="verification.cookieImportChoices.length"
                  type="button"
                  class="btn btn-secondary"
                  data-testid="verification-cookie-import-btn"
                  :disabled="verification.busy || !verification.cookieImportBrowser"
                  @click="verification.importCookiesForDomain(challenge.domain)"
                >
                  {{ $t('ui.import_and_retry') }}
                </button>
                <button
                  type="button"
                  class="btn btn-secondary"
                  data-testid="verification-cookie-file-btn"
                  :disabled="verification.busy"
                  @click="openCookieFileFor(challenge.domain)"
                >
                  {{ $t('ui.import_cookies_file') }}
                </button>
              </div>
            </div>
            <a
              v-if="verification.preferredMode(challenge.domain)"
              class="verification-site-link"
              :href="siteUrl(challenge)"
              target="_blank"
              rel="noopener noreferrer"
              >{{ $t('ui.open_in_a_new_tab')
              }}<template v-if="currentBrowser.name"> ({{ currentBrowser.name }})</template> :
              {{ siteUrl(challenge) }}</a
            >
          </div>
        </details>
      </template>
    </div>

    <input
      ref="cookieFileInput"
      type="file"
      accept=".txt,text/plain"
      class="visually-hidden"
      @change="onCookieFileSelected"
    />
    <p v-if="verification.error" role="alert">{{ tx(verification.error) }}</p>
    <p v-if="verification.job && !unique.some((c) => c.domain === verification.job?.domain)">
      {{ $t('ui.a_verification_window_is_already_open_for') }} {{ tx(verification.job.domain) }}.
      <button class="btn btn-secondary" :disabled="verification.busy" @click="verification.cancel">
        {{ $t('ui.close_this_verification') }}
      </button>
    </p>
  </section>
</template>
<script setup lang="ts">
import { tx } from '@/utils/locale'
import { computed, onMounted, ref } from 'vue'
import { useVerificationStore } from '@/stores/verification'
import type { VerificationCapability } from '@/types/api'
import type { SourceChallenge } from '@/types'
import { detectBrowser } from '@/utils/browser'
const currentBrowser = detectBrowser(navigator.userAgent)
const props = defineProps<{ challenges: SourceChallenge[] }>()
const verification = useVerificationStore()
const cookieFileInput = ref<HTMLInputElement | null>(null)
const pendingCookieDomain = ref('')
function openCookieFileFor(domain: string) {
  pendingCookieDomain.value = domain
  cookieFileInput.value?.click()
}
async function onCookieFileSelected(event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  const domain = pendingCookieDomain.value
  input.value = ''
  if (!file || !domain) return
  const content = await file.text()
  await verification.importCookieFileForDomain(domain, content)
}
function primaryLabel(domain: string) {
  const mode = verification.preferredMode(domain)
  if (mode === 'webview') return 'Vérifier dans la WebView'
  const cap = verification.modes(domain).find((m) => m.id === 'browser')
  if (cap?.headless) return 'Démarrer la vérification sans fenêtre'
  return 'Ouvrir une fenêtre de vérification'
}
function modeReason(reason: VerificationCapability['reason']) {
  const reasons = {
    client_remote:
      'Cette fenêtre doit être ouverte depuis la machine du serveur. Utilisez le lien manuel depuis ce client.',
    android_webview: 'Sur Android, utilisez la WebView de l’application.',
    no_display: 'Le serveur ne dispose pas d’une session graphique.',
    no_browser: 'Aucun navigateur compatible détecté sur la machine du serveur.',
    authenticated_proxy:
      'La capture de cookies ne prend pas en charge les proxys avec authentification.',
    no_webview: 'La WebView est disponible dans l’application native.',
    webview_proxy:
      'La WebView ne peut pas utiliser le proxy de cette source. Choisissez un autre mode.',
  }
  return reason ? reasons[reason] : ''
}
function siteUrl(challenge: SourceChallenge) {
  try {
    const url = new URL(challenge.url || `https://${challenge.domain}/`)
    if (
      ['http:', 'https:'].includes(url.protocol) &&
      url.hostname === challenge.domain &&
      !url.username &&
      !url.password
    )
      return url.href
  } catch {
    /* Use the known source domain. */
  }
  return `https://${challenge.domain}/`
}
const unique = computed(() =>
  props.challenges.filter((c, i, all) => all.findIndex((x) => x.domain === c.domain) === i),
)
onMounted(() => {
  void verification.refresh()
})
</script>
<style scoped>
.verification-prompt {
  padding: 16px;
  border: 1px solid var(--yellow, #d9a441);
  border-radius: var(--radius, 12px);
  background: var(--panel);
}
.verification-prompt p {
  margin: 10px 0;
  color: var(--muted);
  line-height: 1.5;
}
.verification-actions {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 10px;
  margin-top: 12px;
}
.verification-site-link {
  width: 100%;
  overflow-wrap: anywhere;
}
.verification-actions select {
  max-width: 200px;
}
.managed-verification {
  width: 100%;
  color: var(--muted);
}
.verification-mode {
  display: flex;
  flex-direction: column;
  gap: 10px;
  width: 100%;
}
.managed-verification summary {
  cursor: pointer;
}
.verification-cookie-import-row {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
}
.visually-hidden {
  position: absolute;
  width: 1px;
  height: 1px;
  overflow: hidden;
  clip: rect(0 0 0 0);
  white-space: nowrap;
}
</style>
