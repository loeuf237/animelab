import { defineStore } from 'pinia'
import { ref } from 'vue'
import { readPreference, writePreference } from '@/utils/locale'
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

function readLangList(): string[] {
  try {
    const raw = readPreference('extension_enabled_langs')
    if (!raw) return []
    const parsed = JSON.parse(raw)
    if (Array.isArray(parsed)) {
      return parsed.filter((x): x is string => typeof x === 'string').map(normalizeLangCode)
    }
  } catch {
    /* ignore */
  }
  return []
}

export const useExtensionFiltersStore = defineStore('extension-filters', () => {
  // Empty list means "all languages enabled" (default so nothing is unexpectedly hidden)
  const enabledLangs = ref<string[]>(readLangList())
  const showNsfw = ref<boolean>(readBoolean('extension_show_nsfw', true))

  function persistLangs() {
    try {
      writePreference('extension_enabled_langs', JSON.stringify(enabledLangs.value))
    } catch {
      /* ignore */
    }
  }

  function isLangEnabled(code?: string | null): boolean {
    if (enabledLangs.value.length === 0) return true
    return enabledLangs.value.includes(normalizeLangCode(code))
  }

  function toggleLang(code: string, allAvailableCodes: string[]) {
    const norm = normalizeLangCode(code)
    if (enabledLangs.value.length === 0) {
      // Switching from "all" to explicit set with `norm` turned off
      const next = allAvailableCodes.map(normalizeLangCode).filter((c) => c !== norm)
      enabledLangs.value = Array.from(new Set(next))
    } else if (enabledLangs.value.includes(norm)) {
      enabledLangs.value = enabledLangs.value.filter((c) => c !== norm)
    } else {
      enabledLangs.value = [...enabledLangs.value, norm]
    }
    // If every available language is enabled again, collapse back to empty ("all")
    const uniqueAvail = Array.from(new Set(allAvailableCodes.map(normalizeLangCode)))
    if (uniqueAvail.length > 0 && uniqueAvail.every((c) => enabledLangs.value.includes(c))) {
      enabledLangs.value = []
    }
    persistLangs()
  }

  function resetLanguages() {
    enabledLangs.value = []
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
    showNsfw,
    isLangEnabled,
    toggleLang,
    resetLanguages,
    setShowNsfw,
    toggleNsfw,
  }
})
