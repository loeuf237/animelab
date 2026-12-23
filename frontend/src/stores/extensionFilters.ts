import { defineStore } from 'pinia'
import { computed, ref } from 'vue'
import { language, readPreference, writePreference } from '@/utils/locale'
import { normalizeLangCode } from '@/utils/languages'

function readBoolean(key: string, fallback: boolean): boolean {
  try {
    const raw = readPreference(key)
    if (raw === 'true') return true
    if (raw === 'false') return false
  } catch {
    /* ignore */
  }
  return fallback
}

function readCustomLangList(): string[] | null {
  try {
    const raw = readPreference('extension_enabled_langs')
    if (!raw) return null
    const parsed = JSON.parse(raw)
    if (Array.isArray(parsed) && parsed.length > 0) {
      return Array.from(
        new Set(parsed.filter((x): x is string => typeof x === 'string').map(normalizeLangCode)),
      )
    }
  } catch {
    /* ignore */
  }
  return null
}

function defaultEnabledLangs(): string[] {
  const userPrimary = normalizeLangCode(language.value || 'fr')
  return Array.from(new Set([userPrimary, 'all', 'en']))
}

export const useExtensionFiltersStore = defineStore('extension-filters', () => {
  const customLangs = ref<string[] | null>(readCustomLangList())
  const hasCustomLangs = computed<boolean>(() => customLangs.value !== null)
  const enabledLangs = computed<string[]>(() => customLangs.value ?? defaultEnabledLangs())
  const showNsfw = ref<boolean>(readBoolean('extension_show_nsfw', true))

  function persistLangs() {
    try {
      writePreference(
        'extension_enabled_langs',
        customLangs.value ? JSON.stringify(customLangs.value) : '',
      )
    } catch {
      /* ignore */
    }
  }

  function isLangEnabled(code?: string | null): boolean {
    const norm = normalizeLangCode(code)
    return enabledLangs.value.includes(norm)
  }

  function toggleLang(code: string, _allAvailableCodes?: string[]) {
    const norm = normalizeLangCode(code)
    const current = [...enabledLangs.value]
    if (current.includes(norm)) {
      customLangs.value = current.filter((c) => c !== norm)
    } else {
      customLangs.value = [...current, norm]
    }
    persistLangs()
  }

  function resetLanguages() {
    customLangs.value = null
    persistLangs()
  }

  function setShowNsfw(value: boolean) {
    showNsfw.value = value
    try {
      writePreference('extension_show_nsfw', value ? 'true' : 'false')
    } catch {
      /* ignore */
    }
  }

  function toggleNsfw() {
    setShowNsfw(!showNsfw.value)
  }

  return {
    enabledLangs,
    hasCustomLangs,
    showNsfw,
    isLangEnabled,
    toggleLang,
    resetLanguages,
    setShowNsfw,
    toggleNsfw,
  }
})
