import { defineStore } from 'pinia'
import { ref, computed, watch, onScopeDispose } from 'vue'
import { api, ApiError } from '@/api/client'
import type { NetworkSession, NetworkOptions, VerificationMode, VerificationJob } from '@/types/api'
import type { SourceChallenge } from '@/types'
import { detectBrowser } from '@/utils/browser'
import { platformRuntime } from '@/utils/platform'

export function challengeFromError(error: unknown): SourceChallenge | null {
  if (
    error instanceof ApiError &&
    error.data?.code === 'verification_required' &&
    error.data.domain
  )
    return {
      domain: error.data.domain,
      url: error.data.url,
      code: error.data.code,
      error: error.data.error || error.message,
    }
  return null
}

export const useVerificationStore = defineStore('verification', () => {
  const sessions = ref<NetworkSession[]>([])
  const browsers = ref<{ name: string }[]>([])
  const webviewAvailable = ref(false)
  const browser = ref('')
  const cookieImportEnabled = ref(false)
  const cookieImportChoices = ref<Array<{ value: string; label: string }>>([])
  const cookieImportBrowser = ref('')
  const options = ref<NetworkOptions | null>(null)
  const isLoaded = computed(() => options.value !== null)
  const isRefreshing = ref(false)
  function isAndroidNative(): boolean {
    if (platformRuntime.value === 'android') return true
    if (
      typeof window !== 'undefined' &&
      Boolean((window as Window & { AnimeLabAndroid?: unknown }).AnimeLabAndroid)
    ) {
      return true
    }
    return false
  }
  function modes(domain: string): NonNullable<NetworkOptions['modes']> {
    const existing = sessions.value.find((s) => s.domain === domain)?.modes || options.value?.modes
    if (existing?.length) return existing
    if (isAndroidNative()) {
      return [
        { id: 'manual', available: true, capturesCookies: false, reason: null },
        { id: 'browser', available: false, capturesCookies: true, reason: 'android_webview' },
        { id: 'webview', available: true, capturesCookies: true, reason: null },
      ]
    }
    return []
  }
  function preferredMode(domain: string): VerificationMode | null {
    const session = sessions.value.find((s) => s.domain === domain)
    const list = modes(domain)
    const hinted = session?.preferredMode ?? options.value?.preferredMode
    if (hinted && list.some((m) => m.id === hinted && m.available)) return hinted
    const webview = list.find((m) => m.id === 'webview' && m.available)
    if (webview) return 'webview'
    const browserMode = list.find((m) => m.id === 'browser' && m.available)
    if (browserMode) return 'browser'
    if (options.value === null && isAndroidNative()) return 'webview'
    return null
  }
  const canOpenWebView = computed(() => {
    if (options.value !== null) {
      return Boolean(
        options.value.clientLocal && (webviewAvailable.value || browsers.value.length > 0),
      )
    }
    return isAndroidNative()
  })
  const job = ref<VerificationJob | null>(null)
  const busy = ref(false)
  const error = ref('')
  const notice = ref('')
  const pending = new Map<string, { domains: Set<string>; retry: () => Promise<void> }>()
  let refreshing: Promise<void> | null = null

  function waitForVerification(
    key: string,
    challenges: Pick<SourceChallenge, 'domain'>[],
    retry: () => Promise<void>,
  ) {
    if (challenges.length)
      pending.set(key, { domains: new Set(challenges.map((c) => c.domain)), retry })
    else pending.delete(key)
    if (challenges.length) void refresh()
  }
  function clearPending(key: string) {
    pending.delete(key)
  }
  async function refresh() {
    if (refreshing) return refreshing
    isRefreshing.value = true
    refreshing = (async () => {
      try {
        const result = await api.getNetworkSessions()
        options.value = result
        sessions.value = result.sessions
        browsers.value = result.browsers
        webviewAvailable.value = result.webviewAvailable
        if (!browsers.value.some((b) => b.name === browser.value)) {
          const hint = detectBrowser(navigator.userAgent).installedHint
          browser.value =
            (hint ? browsers.value.find((b) => b.name.toLowerCase().includes(hint)) : null)?.name ||
            browsers.value[0]?.name ||
            ''
        }
        if (result.clientLocal && result.platform !== 'android' && !isAndroidNative()) {
          try {
            const cookieRes = await api.getCookieImportBrowsers()
            cookieImportEnabled.value = Boolean(cookieRes.available && cookieRes.enabled)
            const flat: Array<{ value: string; label: string }> = []
            for (const b of cookieRes.browsers || []) {
              if (!b.available) continue
              const profs = b.profiles && b.profiles.length ? b.profiles : [{ id: '', name: '' }]
              for (const p of profs) {
                const value = p.id ? `${b.id}:${p.id}` : b.id
                const label = p.name && profs.length > 1 ? `${b.name} — ${p.name}` : b.name
                flat.push({ value, label })
              }
            }
            cookieImportChoices.value = flat
            if (!flat.some((c) => c.value === cookieImportBrowser.value)) {
              const saved = cookieRes.selectedBrowser || ''
              cookieImportBrowser.value =
                (saved && flat.find((c) => c.value === saved)?.value) || flat[0]?.value || ''
            }
          } catch {
            cookieImportEnabled.value = false
            cookieImportChoices.value = []
          }
        } else {
          cookieImportEnabled.value = false
          cookieImportChoices.value = []
        }
      } catch {
        /* Retry on the next poll if the server is restarting. */
      } finally {
        isRefreshing.value = false
      }
    })()
    try {
      await refreshing
    } finally {
      refreshing = null
    }
  }
  async function start(domain: string, mode: VerificationMode | 'auto' = 'auto') {
    if (busy.value || job.value) return
    busy.value = true
    error.value = ''
    notice.value = ''
    try {
      if (!options.value) {
        await refresh()
      }
      const effectiveMode =
        mode === 'auto' ? preferredMode(domain) || (isAndroidNative() ? 'webview' : 'auto') : mode
      job.value = await api.startNetworkVerification(domain, browser.value, effectiveMode)
    } catch (exc) {
      error.value = exc instanceof Error ? exc.message : 'Impossible d’ouvrir la vérification.'
    } finally {
      busy.value = false
    }
  }
  async function openWebView(url: string) {
    if (!url || busy.value || job.value) return
    busy.value = true
    error.value = ''
    notice.value = ''
    try {
      if (!options.value) {
        await refresh()
      }
      const effectiveMode = isAndroidNative() && !options.value?.preferredMode ? 'webview' : 'auto'
      job.value = await api.openWebView(url, browser.value, effectiveMode)
    } catch (exc) {
      error.value =
        exc instanceof Error ? exc.message : 'Impossible d’ouvrir cette URL dans la WebView.'
    } finally {
      busy.value = false
    }
  }
  let timer: ReturnType<typeof setTimeout> | null = null
  async function verified(result: { domain: string; resumed?: number; accessVerified?: boolean }) {
    job.value = null
    const retries = [...pending.entries()].filter(([, request]) =>
      request.domains.has(result.domain),
    )
    for (const [key] of retries) pending.delete(key)
    await Promise.allSettled(retries.map(([, request]) => request.retry()))
    notice.value =
      result.accessVerified === false
        ? 'Session WebView récupérée. Les opérations en attente ont été relancées ; leur résultat déterminera si le site accepte l’accès.'
        : retries.length
          ? 'Accès vérifié. La recherche ou le catalogue a été actualisé.'
          : `Accès vérifié. ${result.resumed || 0} téléchargement(s) repris.`
    await refresh()
  }
  async function poll(id: string) {
    if (job.value?.id !== id) return
    if (!busy.value) {
      try {
        const result = await api.getVerificationStatus(id)
        if (job.value?.id !== id) return
        if (result.status === 'completed') {
          busy.value = true
          try {
            await verified(result)
          } finally {
            busy.value = false
          }
          return
        }
      } catch (exc) {
        if (exc instanceof ApiError && exc.status === 404 && job.value?.id === id) job.value = null
      }
    }
    if (job.value?.id === id)
      timer = setTimeout(() => {
        void poll(id)
      }, 2000)
  }
  watch(job, (value) => {
    if (timer) clearTimeout(timer)
    timer = value
      ? setTimeout(() => {
          void poll(value.id)
        }, 1000)
      : null
  })
  onScopeDispose(() => {
    if (timer) clearTimeout(timer)
  })
  async function complete() {
    if (!job.value || busy.value) return
    busy.value = true
    error.value = ''
    try {
      const result = await api.completeNetworkVerification(job.value.id)
      await verified(result)
    } catch (exc) {
      error.value = exc instanceof Error ? exc.message : 'Le site demande encore une vérification.'
      if (
        exc instanceof ApiError &&
        exc.status === 400 &&
        /expir|introuvable|fermé/.test(exc.message)
      )
        job.value = null
    } finally {
      busy.value = false
    }
  }
  async function retry(domain: string) {
    if (busy.value) return
    busy.value = true
    error.value = ''
    try {
      await api.recheckNetworkSource(domain)
      const retries = [...pending.entries()].filter(([, request]) => request.domains.has(domain))
      for (const [key] of retries) pending.delete(key)
      await Promise.allSettled(retries.map(([, request]) => request.retry()))
      await refresh()
    } catch (exc) {
      error.value = exc instanceof Error ? exc.message : 'Le site demande encore une vérification.'
    } finally {
      busy.value = false
    }
  }
  async function importCookiesForDomain(domain: string, browserSpec?: string) {
    if (busy.value) return
    const selected = (browserSpec || cookieImportBrowser.value || '').trim()
    if (!selected) return
    busy.value = true
    error.value = ''
    notice.value = ''
    try {
      const res = await api.importCookiesFromBrowser({ browser: selected, domain })
      if (!res.imported) {
        error.value = 'Aucun cookie correspondant trouvé pour cette source dans ce profil.'
        return
      }
      await verified({ domain, resumed: res.resumed, accessVerified: true })
    } catch (exc) {
      error.value = exc instanceof Error ? exc.message : 'Impossible d’importer les cookies.'
    } finally {
      busy.value = false
    }
  }
  async function importCookieFileForDomain(domain: string, content: string) {
    if (busy.value || !content.trim()) return
    busy.value = true
    error.value = ''
    notice.value = ''
    try {
      const res = await api.importCookiesFromFile({ content, domain })
      if (!res.imported) {
        error.value = 'Aucun cookie correspondant trouvé dans ce fichier.'
        return
      }
      await verified({ domain, resumed: res.resumed, accessVerified: true })
    } catch (exc) {
      error.value = exc instanceof Error ? exc.message : 'Impossible d’importer le fichier.'
    } finally {
      busy.value = false
    }
  }
  async function cancel() {
    if (!job.value || busy.value) return
    busy.value = true
    try {
      await api.cancelNetworkVerification(job.value.id)
      job.value = null
      error.value = ''
    } catch (exc) {
      error.value = exc instanceof Error ? exc.message : 'Impossible de fermer la vérification.'
    } finally {
      busy.value = false
    }
  }
  return {
    options,
    isLoaded,
    isRefreshing,
    modes,
    preferredMode,
    canOpenWebView,
    sessions,
    browsers,
    browser,
    cookieImportEnabled,
    cookieImportChoices,
    cookieImportBrowser,
    job,
    busy,
    error,
    notice,
    webviewAvailable,
    waitForVerification,
    clearPending,
    refresh,
    start,
    openWebView,
    complete,
    cancel,
    retry,
    importCookiesForDomain,
    importCookieFileForDomain,
  }
})
