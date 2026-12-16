import { defineStore } from 'pinia'
import { ref } from 'vue'
import { api } from '@/api/client'
import { bundledCatalogs, i18n, setI18nLocale } from '@/i18n'
import { language, applyLanguage, type Language } from '@/utils/locale'
import { isAndroidEngineBooting, waitForAndroidEngine } from '@/utils/platform'

export const useI18nStore = defineStore('i18n', () => {
  const currentLang = language
  const translations = ref<Record<string, string>>(bundledCatalogs[currentLang.value])
  const isLoaded = ref(false)
  let generation = 0
  async function load(lang: Language) {
    const current = ++generation
    setI18nLocale(lang)
    translations.value = bundledCatalogs[lang]
    if (isAndroidEngineBooting()) {
      const engine = await waitForAndroidEngine()
      if (current !== generation || !engine.ready) {
        if (current === generation) isLoaded.value = true
        return
      }
    }
    try {
      const res = await api.getTranslations(lang)
      if (current === generation && res?.translations) {
        translations.value = { ...bundledCatalogs[lang], ...res.translations }
        i18n.global.mergeLocaleMessage(lang, res.translations)
      }
    } catch {
      /* Bundled catalogs keep translations available offline. */
    } finally {
      if (current === generation) isLoaded.value = true
    }
  }
  async function init() {
    applyLanguage(currentLang.value)
    setI18nLocale(currentLang.value)
    await load(currentLang.value)
  }
  async function changeLanguage(lang: Language) {
    if (lang !== 'fr' && lang !== 'en') return
    applyLanguage(lang, true)
    setI18nLocale(lang)
    const loading = load(lang)
    try {
      await api.setLanguage(lang)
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
  return { currentLang, translations, isLoaded, init, changeLanguage, t }
})
