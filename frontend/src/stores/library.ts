import { defineStore } from 'pinia'
import { ref } from 'vue'
import { api } from '@/api/client'
import { useNotifications } from '@/stores/notifications'
import { isAndroidEngineBooting, platformRuntime, waitForAndroidEngine } from '@/utils/platform'
import type { AutoDownloadOptions, FavoriteItem, HistoryItem } from '@/types'

const FAVORITES_CACHE_KEY = 'animelab_library_favorites_v1'
const HISTORY_CACHE_KEY = 'animelab_library_history_v1'
const WATCHED_CACHE_KEY = 'animelab_library_watched_v1'
const PENDING_WATCHED_KEY = 'animelab_library_pending_watched_v1'

interface PendingWatchedMutation {
  animeUrl: string
  animeName: string
  episodeNumber: string
  watched: boolean
  version: string
  updatedAt: number
}

function readCachedJson<T>(key: string): T | null {
  try {
    const raw = globalThis.localStorage?.getItem(key)
    if (!raw) return null
    return JSON.parse(raw) as T
  } catch {
    return null
  }
}

function writeCachedJson(key: string, value: unknown): void {
  try {
    globalThis.localStorage?.setItem(key, JSON.stringify(value))
  } catch {
    /* ignore storage quota errors */
  }
}

function readCachedArray<T>(key: string): T[] | null {
  const parsed = readCachedJson<unknown>(key)
  return Array.isArray(parsed) ? (parsed as T[]) : null
}

function writeCachedArray<T>(key: string, items: T[]): void {
  writeCachedJson(key, items)
}

function readCachedWatchedMap(): Record<string, Record<string, boolean>> {
  const parsed = readCachedJson<unknown>(WATCHED_CACHE_KEY)
  if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) return {}
  return parsed as Record<string, Record<string, boolean>>
}

function writeCachedWatchedMap(map: Record<string, Record<string, boolean>>): void {
  const keys = Object.keys(map)
  if (keys.length <= 200) {
    writeCachedJson(WATCHED_CACHE_KEY, map)
    return
  }
  const trimmed: Record<string, Record<string, boolean>> = {}
  for (const k of keys.slice(keys.length - 200)) {
    trimmed[k] = map[k]
  }
  writeCachedJson(WATCHED_CACHE_KEY, trimmed)
}

function isOfflineOrServerUnreachable(err: unknown): boolean {
  if (typeof navigator !== 'undefined' && navigator.onLine === false) return true
  if (isAndroidEngineBooting()) return true
  const status =
    err && typeof err === 'object' && 'status' in err
      ? Number((err as { status?: unknown }).status)
      : 0
  return status === 0 || status === 502 || status === 503 || status === 504
}

export const useLibraryStore = defineStore('library', () => {
  const cachedFavorites = readCachedArray<FavoriteItem>(FAVORITES_CACHE_KEY)
  const cachedHistory = readCachedArray<HistoryItem>(HISTORY_CACHE_KEY)
  const favorites = ref<FavoriteItem[]>(cachedFavorites ?? [])
  const history = ref<HistoryItem[]>(cachedHistory ?? [])
  const watchedMap = ref<Record<string, Record<string, boolean>>>(readCachedWatchedMap())
  const pendingWatched = ref<PendingWatchedMutation[]>(
    readCachedArray<PendingWatchedMutation>(PENDING_WATCHED_KEY) ?? [],
  )
  let flushingWatched = false
  const isLoading = ref(false)
  const hasLoadedFavorites = ref(Boolean(cachedFavorites))
  const isLoadingHistory = ref(false)
  const favoritesError = ref('')
  const isOffline = ref(
    typeof navigator !== 'undefined' && typeof navigator.onLine === 'boolean'
      ? !navigator.onLine
      : false,
  )
  const notifications = useNotifications()

  function persistPendingWatched() {
    if (pendingWatched.value.length > 200) {
      pendingWatched.value = pendingWatched.value.slice(pendingWatched.value.length - 200)
    }
    writeCachedArray(PENDING_WATCHED_KEY, pendingWatched.value)
  }

  async function flushPendingWatched() {
    if (flushingWatched || pendingWatched.value.length === 0) return
    if (isAndroidEngineBooting()) return
    if (
      typeof navigator !== 'undefined' &&
      navigator.onLine === false &&
      platformRuntime.value !== 'android'
    )
      return
    flushingWatched = true
    try {
      const queue = [...pendingWatched.value]
      const remaining: PendingWatchedMutation[] = []
      for (let i = 0; i < queue.length; i++) {
        const item = queue[i]
        try {
          await api.markEpisodeWatched({
            animeUrl: item.animeUrl,
            animeName: item.animeName,
            episodeNumber: item.episodeNumber,
            watched: item.watched,
            version: item.version,
          })
        } catch (err) {
          if (isOfflineOrServerUnreachable(err)) {
            remaining.push(...queue.slice(i))
            break
          }
        }
      }
      pendingWatched.value = remaining
      persistPendingWatched()
    } finally {
      flushingWatched = false
    }
  }

  if (typeof window !== 'undefined') {
    window.addEventListener('online', () => {
      isOffline.value = false
      void flushPendingWatched()
    })
    window.addEventListener('offline', () => {
      isOffline.value = true
    })
    window.addEventListener('animelab:engine-ready', () => {
      void flushPendingWatched()
    })
  }

  async function fetchFavorites() {
    if (isAndroidEngineBooting()) {
      const engine = await waitForAndroidEngine()
      if (!engine.ready) return
    }
    void flushPendingWatched()
    isLoading.value = true
    favoritesError.value = ''
    try {
      const res = await api.getFavorites()
      if (Array.isArray(res)) {
        favorites.value = res
        hasLoadedFavorites.value = true
        writeCachedArray(FAVORITES_CACHE_KEY, res)
      }
    } catch (e) {
      if (hasLoadedFavorites.value && favorites.value.length > 0) {
        isOffline.value = true
      } else {
        favoritesError.value =
          e instanceof Error ? e.message : 'Impossible de charger la bibliothèque.'
      }
      console.error('[LibraryStore] fetchFavorites error:', e)
    } finally {
      isLoading.value = false
    }
  }

  async function fetchHistory(animeName?: string) {
    if (isAndroidEngineBooting()) {
      const engine = await waitForAndroidEngine()
      if (!engine.ready) return
    }
    isLoadingHistory.value = true
    try {
      const res = await api.getHistory(animeName)
      if (Array.isArray(res)) {
        history.value = res
        if (!animeName) writeCachedArray(HISTORY_CACHE_KEY, res.slice(0, 120))
      }
    } catch (e) {
      console.error('[LibraryStore] fetchHistory error:', e)
    } finally {
      isLoadingHistory.value = false
    }
  }

  async function loadWatchedForAnime(animeUrl: string) {
    if (!animeUrl) return
    if (isAndroidEngineBooting()) {
      const engine = await waitForAndroidEngine()
      if (!engine.ready) return
    }
    await flushPendingWatched()
    try {
      const progressList = await api.getProgress(animeUrl)
      if (Array.isArray(progressList)) {
        if (!watchedMap.value[animeUrl]) {
          watchedMap.value[animeUrl] = {}
        }
        for (const p of progressList) {
          const epNum = p.episodeNumber ?? p.episode_number
          const ver = p.version || ''
          if (epNum !== undefined && epNum !== null) {
            watchedMap.value[animeUrl][`${epNum}-${ver}`] = p.isWatched ?? p.watched ?? true
          }
        }
        writeCachedWatchedMap(watchedMap.value)
      }
    } catch (e) {
      console.debug('[LibraryStore] loadWatchedForAnime error:', e)
    }
  }

  async function toggleFavorite(
    payload: {
      url: string
      title: string
      imageUrl: string
      source: string
      autoDownload?: boolean
    } & AutoDownloadOptions,
  ) {
    if (isLoading.value && favorites.value.length === 0) {
      await fetchFavorites()
    }
    const isFav = favorites.value.some((f) => f.url === payload.url)
    const previous = favorites.value.find((f) => f.url === payload.url)
    try {
      if (isFav) {
        await api.removeFavorite(payload.url)
      } else {
        await api.addFavorite(payload)
      }
      await fetchFavorites()
      if (isFav) {
        const saved = { ...payload, ...previous }
        notifications.notify(`${payload.title} retiré de la bibliothèque.`, 'info', {
          label: 'Annuler',
          async run() {
            // Restoring twice must never toggle the favorite off again.
            if (!favorites.value.some((f) => f.url === saved.url)) await api.addFavorite(saved)
            await fetchFavorites()
          },
        })
      } else notifications.notify(`${payload.title} ajouté à la bibliothèque.`)
      return { isFavorite: !isFav }
    } catch (e) {
      console.error('[LibraryStore] toggleFavorite error:', e)
      throw e
    }
  }

  async function toggleAutoDownload(
    url: string,
    current: boolean,
    options: AutoDownloadOptions = {},
  ) {
    const item = favorites.value.find((f) => f.url === url)
    const targetState = !current
    if (item) item.autoDownload = targetState
    try {
      const res = await api.toggleAutoDownload(url, targetState, options)
      if (item && res.favorite) Object.assign(item, res.favorite)
      notifications.notify(`Téléchargement automatique ${targetState ? 'activé' : 'désactivé'}.`)
      return res
    } catch (e) {
      if (item) item.autoDownload = current // Rollback
      notifications.notify(
        e instanceof Error ? e.message : 'Impossible de modifier le téléchargement automatique.',
        'error',
      )
      console.error('[LibraryStore] toggleAutoDownload error:', e)
      throw e
    }
  }

  async function saveAutoDownload(favorite: FavoriteItem, options: AutoDownloadOptions) {
    const res = await api.toggleAutoDownload(favorite.url, favorite.autoDownload, options)
    const item = favorites.value.find((f) => f.url === favorite.url)
    if (item && res.favorite) Object.assign(item, res.favorite)
    return res
  }

  async function bulkRemoveFavorites(urls: string[], deleteDiskFiles = false) {
    const cleanUrls = Array.from(new Set(urls.map((u) => u.trim()).filter(Boolean)))
    if (cleanUrls.length === 0) {
      return { success: true, removedCount: 0, deletedFilesCount: 0, hiddenLocalUrls: [] }
    }
    const previous = favorites.value
      .filter((item) => cleanUrls.includes(item.url))
      .map((item) => ({ ...item }))
    const res = await api.bulkRemoveFavorites(cleanUrls, deleteDiskFiles)
    await fetchFavorites()
    const count = res.removedCount || previous.length
    const msg =
      deleteDiskFiles && res.deletedFilesCount > 0
        ? `${count} série(s) retirée(s) (${res.deletedFilesCount} fichier(s) supprimé(s)).`
        : `${count} série(s) retirée(s) de la bibliothèque.`
    if (!deleteDiskFiles && previous.length > 0) {
      notifications.notify(msg, 'info', {
        label: 'Annuler',
        async run() {
          for (const item of previous) {
            if (!favorites.value.some((f) => f.url === item.url)) {
              await api.addFavorite(item)
            }
          }
          await fetchFavorites()
        },
      })
    } else {
      notifications.notify(msg, 'info')
    }
    return res
  }

  async function bulkMarkFavoritesWatched(urls: string[], watched: boolean) {
    const cleanUrls = Array.from(new Set(urls.map((u) => u.trim()).filter(Boolean)))
    if (cleanUrls.length === 0) {
      return { success: true, updatedSeries: 0, updatedEpisodes: 0 }
    }
    const res = await api.bulkMarkFavoritesWatched(cleanUrls, watched)
    // Refresh cached watchedMap for touched series
    for (const url of cleanUrls) {
      if (watchedMap.value[url]) {
        for (const key of Object.keys(watchedMap.value[url])) {
          watchedMap.value[url][key] = watched
        }
      }
    }
    writeCachedWatchedMap(watchedMap.value)
    await fetchFavorites()
    return res
  }

  async function clearAllFavorites() {
    const previous = favorites.value.map((item) => ({ ...item }))
    const res = await api.clearAllFavorites()
    await fetchFavorites()
    notifications.notify('Bibliothèque vidée.', 'info', {
      label: 'Annuler',
      async run() {
        for (const item of previous) {
          if (!favorites.value.some((favorite) => favorite.url === item.url))
            await api.addFavorite(item)
        }
        await fetchFavorites()
      },
    })
    return res
  }

  async function markWatched(
    animeUrl: string,
    episodeNumber: string | number,
    watched: boolean,
    version = '',
    animeName = '',
  ) {
    const epStr = String(episodeNumber)
    const key = `${epStr}-${version}`
    if (!watchedMap.value[animeUrl]) {
      watchedMap.value[animeUrl] = {}
    }
    const previous = watchedMap.value[animeUrl][key]
    // Mise à jour optimiste + sauvegarde locale immédiate
    watchedMap.value[animeUrl][key] = watched
    writeCachedWatchedMap(watchedMap.value)

    const enqueueOffline = () => {
      pendingWatched.value = pendingWatched.value.filter(
        (m) => !(m.animeUrl === animeUrl && m.episodeNumber === epStr && m.version === version),
      )
      pendingWatched.value.push({
        animeUrl,
        animeName,
        episodeNumber: epStr,
        watched,
        version,
        updatedAt: Date.now(),
      })
      persistPendingWatched()
    }

    if (isAndroidEngineBooting()) {
      enqueueOffline()
      return
    }

    try {
      await api.markEpisodeWatched({ animeUrl, animeName, episodeNumber: epStr, watched, version })
    } catch (e) {
      if (isOfflineOrServerUnreachable(e)) {
        enqueueOffline()
        return
      }
      // Rollback uniquement sur rejet serveur explicite (4xx)
      if (previous !== undefined) {
        watchedMap.value[animeUrl][key] = previous
      } else {
        delete watchedMap.value[animeUrl][key]
      }
      writeCachedWatchedMap(watchedMap.value)
      console.error('[LibraryStore] markWatched error:', e)
      throw e
    }
  }

  function isWatched(
    animeUrl: string,
    episodeNumber: string | number,
    version = '',
  ): boolean | undefined {
    return watchedMap.value[animeUrl]?.[`${episodeNumber}-${version}`]
  }

  return {
    favorites,
    history,
    watchedMap,
    pendingWatched,
    isLoading,
    hasLoadedFavorites,
    isLoadingHistory,
    favoritesError,
    isOffline,
    fetchFavorites,
    fetchHistory,
    loadWatchedForAnime,
    flushPendingWatched,
    toggleFavorite,
    toggleAutoDownload,
    saveAutoDownload,
    bulkRemoveFavorites,
    bulkMarkFavoritesWatched,
    clearAllFavorites,
    markWatched,
    isWatched,
  }
})
