import { defineStore } from 'pinia'
import { computed, ref } from 'vue'
import { api } from '@/api/client'
import { bundledCatalogs, ensureLocaleLoaded, i18n, setI18nLocale } from '@/i18n'
import {
  CONTRIBUTE_TRANSLATIONS_URL,
  LOCALE_MANIFEST,
  SUPPORTED_LANGUAGES,
  applyLanguage,
  getLocaleMeta,
  language,
  matchSupportedLanguage,
  type Language,
  type LocaleMeta,
} from '@/utils/locale'
import { isAndroidEngineBooting, waitForAndroidEngine } from '@/utils/platform'

export const useI18nStore = defineStore('i18n', () => {
  const currentLang = language
  const languages = ref<LocaleMeta[]>(LOCALE_MANIFEST.map((item) => ({ ...item })))
  const contributeUrl = ref<string>(CONTRIBUTE_TRANSLATIONS_URL)
  const translations = ref<Record<string, string>>(
    bundledCatalogs[currentLang.value] || bundledCatalogs.en || {},
  )
  const isLoaded = ref(false)
  let generation = 0

  const currentMeta = computed<LocaleMeta>(() => getLocaleMeta(currentLang.value))
  const isCommunityLanguage = computed<boolean>(() => currentMeta.value.tier !== 'official')

  async function load(lang: Language) {
    const current = ++generation
    await ensureLocaleLoaded(lang)
    if (current !== generation) return
    setI18nLocale(lang)
    translations.value = bundledCatalogs[lang] || bundledCatalogs.en || {}
    if (isAndroidEngineBooting()) {
      const engine = await waitForAndroidEngine()
      if (current !== generation || !engine.ready) {
        if (current === generation) isLoaded.value = true
        return
      }
    }
    try {
      const res = await api.getTranslations(lang)
      if (current === generation && res) {
        if (res.contributeUrl) {
          contributeUrl.value = res.contributeUrl
        }
        if (Array.isArray(res.languages) && res.languages.length) {
          languages.value = res.languages.map((entry) => ({
            ...getLocaleMeta(entry.code),
            code: entry.code,
            nativeName: entry.nativeName,
            dir: entry.dir === 'rtl' ? 'rtl' : 'ltr',
            fallback: entry.fallback,
            tier: entry.tier,
            completion: entry.completion,
          }))
        }
        if (res.translations) {
          translations.value = { ...(bundledCatalogs[lang] || {}), ...res.translations }
          i18n.global.mergeLocaleMessage(lang, res.translations)
        }
      }
    } catch {
      /* Bundled & lazy-loaded static catalogs keep translations available offline. */
    } finally {
      if (current === generation) isLoaded.value = true
    }
  }

  async function init() {
    applyLanguage(currentLang.value)
    await load(currentLang.value)
  }

  async function changeLanguage(lang: Language) {
    const resolved = matchSupportedLanguage(lang)
    if (!resolved) return
    applyLanguage(resolved, true)
    await ensureLocaleLoaded(resolved)
    setI18nLocale(resolved)
    const loading = load(resolved)
    try {
      await api.setLanguage(resolved)
    } catch {
      /* Local preference remains authoritative. */
    }
    await loading
    // Concurrent server responses must not overwrite the latest local choice.
    applyLanguage(currentLang.value, true)
    setI18nLocale(currentLang.value)
  }

  function t(key: string, params?: Record<string, string | number>): string {
    if (i18n.global.te(key)) {
      return i18n.global.t(key, params ?? {})
    }
    let text = translations.value[key] || key
    for (const [name, value] of Object.entries(params || {}))
      text = text.split(`{${name}}`).join(String(value))
    return text
  }

  return {
    currentLang,
    currentMeta,
    isCommunityLanguage,
    languages,
    contributeUrl,
    supportedLanguages: SUPPORTED_LANGUAGES,
    translations,
    isLoaded,
    init,
    changeLanguage,
    t,
  }
})
