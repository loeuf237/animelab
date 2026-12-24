import { defineStore } from 'pinia'
import { computed, ref } from 'vue'
import { readPreference, writePreference } from '@/utils/locale'
import { platformRuntime, triggerHaptic } from '@/utils/platform'
import { useLibraryStore } from '@/stores/library'
import { useStartupStore } from '@/stores/startup'

export interface LongPressAnimePayload {
  url: string
  title: string
  imageUrl: string
  source: string
}

function readSavedEnabled(): boolean {
  try {
    const raw = readPreference('long_press_library')
    if (raw === 'false') return false
    if (raw === 'true') return true
  } catch {
    /* ignore */
  }
  return true
}

export const useLongPressLibraryStore = defineStore('long-press-library', () => {
  const localEnabled = ref<boolean>(readSavedEnabled())
  const pendingRemove = ref<LongPressAnimePayload | null>(null)
  const busy = ref(false)

  const startupStore = useStartupStore()
  const libraryStore = useLibraryStore()

  const enabled = computed<boolean>(() => {
    const serverPref = startupStore.snapshot?.preferences?.longPressLibrary
    if (typeof serverPref === 'boolean') return serverPref
    return localEnabled.value
  })

  const isActiveOnDevice = computed(() => platformRuntime.value === 'android' && enabled.value)

  async function setEnabled(value: boolean) {
    localEnabled.value = value
    try {
      writePreference('long_press_library', value ? 'true' : 'false')
    } catch {
      /* ignore */
    }
    try {
      await startupStore.save({ longPressLibrary: value })
    } catch {
      /* keep local choice */
    }
  }

  function normalizeUrl(url?: string | null): string {
    return (url || '').trim().replace(/\/+$/, '').toLowerCase()
  }

  function isInLibrary(url?: string | null): boolean {
    const target = normalizeUrl(url)
    if (!target) return false
    return libraryStore.favorites.some((f) => normalizeUrl(f.url) === target)
  }

  async function handleLongPress(payload: LongPressAnimePayload) {
    if (!payload.url || busy.value) return
    if (!libraryStore.hasLoadedFavorites && !libraryStore.isLoading) {
      await libraryStore.fetchFavorites()
    }
    if (isInLibrary(payload.url)) {
      triggerHaptic('impact')
      pendingRemove.value = payload
      return
    }
    triggerHaptic('confirm')
    busy.value = true
    try {
      await libraryStore.toggleFavorite({
        url: payload.url,
        title: payload.title,
        imageUrl: payload.imageUrl || '',
        source: payload.source || 'french-manga',
      })
    } finally {
      busy.value = false
    }
  }

  async function confirmRemove() {
    const target = pendingRemove.value
    if (!target || busy.value) return
    busy.value = true
    try {
      await libraryStore.toggleFavorite({
        url: target.url,
        title: target.title,
        imageUrl: target.imageUrl || '',
        source: target.source || 'french-manga',
      })
      pendingRemove.value = null
    } finally {
      busy.value = false
    }
  }

  function cancelRemove() {
    pendingRemove.value = null
  }

  return {
    enabled,
    isActiveOnDevice,
    pendingRemove,
    busy,
    setEnabled,
    isInLibrary,
    handleLongPress,
    confirmRemove,
    cancelRemove,
  }
})
