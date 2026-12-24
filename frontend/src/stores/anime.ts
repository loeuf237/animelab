import { defineStore } from 'pinia'
import { ref } from 'vue'
import { api } from '@/api/client'
import type {
  AnimeDetailResponse,
  AnimeResult,
  HomeFeedResponse,
  HomeSummaryResponse,
} from '@/types'
import type { SourceChallenge } from '@/types'
import { useVerificationStore, challengeFromError } from './verification'

const DETAIL_CACHE_KEY = 'animelab_detail_cache_v1'
const MAX_CACHED_DETAILS = 20

function _detailCacheKey(url: string, source: string): string {
  return `${(source || '').trim().toLowerCase()}::${(url || '').trim().replace(/\/+$/, '')}`
}

function _readDetailCacheMap(): Record<string, { savedAt: number; payload: AnimeDetailResponse }> {
  try {
    const raw = globalThis.localStorage?.getItem(DETAIL_CACHE_KEY)
    if (!raw) return {}
    const parsed = JSON.parse(raw)
    return parsed && typeof parsed === 'object' ? parsed : {}
  } catch {
    return {}
  }
}

function _getCachedDetail(url: string, source: string): AnimeDetailResponse | null {
  const map = _readDetailCacheMap()
  const hit = map[_detailCacheKey(url, source)]
  return hit?.payload ?? null
}

function _saveCachedDetail(url: string, source: string, payload: AnimeDetailResponse): void {
  try {
    const map = _readDetailCacheMap()
    const key = _detailCacheKey(url, source)
    map[key] = { savedAt: Date.now(), payload }
    const keys = Object.keys(map).sort((a, b) => (map[b]?.savedAt || 0) - (map[a]?.savedAt || 0))
    const trimmed: Record<string, { savedAt: number; payload: AnimeDetailResponse }> = {}
    for (const k of keys.slice(0, MAX_CACHED_DETAILS)) {
      if (map[k]) trimmed[k] = map[k]!
    }
    globalThis.localStorage?.setItem(DETAIL_CACHE_KEY, JSON.stringify(trimmed))
  } catch {
    /* ignore storage quota errors */
  }
}

export const useAnimeStore = defineStore('anime', () => {
  const homeSummary = ref<HomeSummaryResponse | null>(null)
  const homeFeed = ref<HomeFeedResponse | null>(null)
  const currentDetail = ref<AnimeDetailResponse | null>(null)
  const searchResults = ref<AnimeResult[]>([])
  const searchQuery = ref('')
  const selectedSource = ref('all')
  const isSummaryLoading = ref(false)
  const isReleasesLoading = ref(false)
  const isLoading = ref(false)
  const isDetailLoading = ref(false)
  const isDetailRefreshing = ref(false)
  const isOfflineSnapshot = ref(false)
  const error = ref<string | null>(null)
  const searchChallenges = ref<SourceChallenge[]>([])
  const searchWarnings = ref<{ source: string; message: string; url?: string; domain?: string }[]>(
    [],
  )
  let searchSequence = 0
  let detailSequence = 0
  let summaryPromise: Promise<void> | null = null
  let feedPromise: Promise<void> | null = null
  const loadedFeedSources = ref<Set<string>>(new Set())
  const sourceFeedPromises = new Map<string, Promise<void>>()
  const detailChallenges = ref<SourceChallenge[]>([])

  async function fetchHomeSummary(force = false) {
    if (homeSummary.value && !force) return
    if (summaryPromise && !force) return summaryPromise
    isSummaryLoading.value = true
    summaryPromise = (async () => {
      try {
        homeSummary.value = await api.getHomeSummary()
      } catch (err) {
        console.debug('[useAnimeStore] fetchHomeSummary skipped:', err)
      } finally {
        isSummaryLoading.value = false
        summaryPromise = null
      }
    })()
    return summaryPromise
  }

  function _mergeSingleSourceFeed(sourceId: string, partial: HomeFeedResponse) {
    const prev = homeFeed.value
    if (!prev) {
      homeFeed.value = partial
      return
    }
    const mergedLatest = { ...(prev.latestReleases || {}) }
    if (
      partial.latestReleases &&
      Object.prototype.hasOwnProperty.call(partial.latestReleases, sourceId)
    ) {
      mergedLatest[sourceId] = partial.latestReleases[sourceId] || []
    }
    const mergedExt = { ...(prev.extensionsReleases || {}) }
    if (partial.extensionsReleases && partial.extensionsReleases[sourceId]) {
      mergedExt[sourceId] = partial.extensionsReleases[sourceId]
    }
    const mergedChallenges = [
      ...(prev.challenges || []).filter((c) => c.source !== sourceId),
      ...(partial.challenges || []).filter((c) => c.source === sourceId),
    ]
    const mergedErrors = [
      ...(prev.errors || []).filter((e) => e.source !== sourceId),
      ...(partial.errors || []).filter((e) => e.source === sourceId),
    ]
    homeFeed.value = {
      ...prev,
      latestReleases: mergedLatest,
      extensionsReleases: mergedExt,
      challenges: mergedChallenges,
      errors: mergedErrors,
      favorites: partial.favorites ?? prev.favorites,
      recentHistory: partial.recentHistory ?? prev.recentHistory,
      enabledNativeSources: partial.enabledNativeSources ?? prev.enabledNativeSources,
      enabledExtensions: partial.enabledExtensions ?? prev.enabledExtensions,
      latestFrenchManga:
        sourceId === 'french-manga'
          ? (partial.latestFrenchManga ?? prev.latestFrenchManga)
          : prev.latestFrenchManga,
      latestFrenchStream:
        sourceId === 'french-stream'
          ? (partial.latestFrenchStream ?? prev.latestFrenchStream)
          : prev.latestFrenchStream,
      latestVoirAnime:
        sourceId === 'voir-anime'
          ? (partial.latestVoirAnime ?? prev.latestVoirAnime)
          : prev.latestVoirAnime,
      latestAnimePahe:
        sourceId === 'animepahe'
          ? (partial.latestAnimePahe ?? prev.latestAnimePahe)
          : prev.latestAnimePahe,
    }
  }

  async function fetchHomeFeedForSource(
    sourceId: string,
    force = false,
    options?: { silent?: boolean },
  ) {
    const clean = (sourceId || '').trim().toLowerCase()
    if (!clean || clean === 'all') {
      return fetchHomeFeed(force, options)
    }
    if (!force && loadedFeedSources.value.has(clean)) return
    const existing = sourceFeedPromises.get(clean)
    if (existing && !force) return existing
    const silent = Boolean(options?.silent)
    isReleasesLoading.value = true
    isLoading.value = true
    if (!silent) error.value = null
    const work = (async () => {
      try {
        const feed = await api.getHomeFeed(clean)
        _mergeSingleSourceFeed(clean, feed)
        const nextSet = new Set(loadedFeedSources.value)
        nextSet.add(clean)
        loadedFeedSources.value = nextSet
        error.value = null
        useVerificationStore().waitForVerification(
          `home-feed-${clean}`,
          (feed.challenges || []).filter((c) => c.source === clean),
          async () => {
            await fetchHomeFeedForSource(clean, true)
          },
        )
      } catch (err: any) {
        if (!silent) {
          error.value = err.message || 'Impossible de charger le flux'
        }
        console.error('[useAnimeStore] fetchHomeFeedForSource error:', err)
      } finally {
        isReleasesLoading.value = sourceFeedPromises.size > 1
        isLoading.value = sourceFeedPromises.size > 1
        sourceFeedPromises.delete(clean)
      }
    })()
    sourceFeedPromises.set(clean, work)
    return work
  }

  async function fetchHomeFeed(force = false, options?: { silent?: boolean }) {
    if (homeFeed.value && !force) return
    if (feedPromise && !force) return feedPromise
    const silent = Boolean(options?.silent)
    isReleasesLoading.value = true
    isLoading.value = true
    if (!silent) error.value = null
    feedPromise = (async () => {
      try {
        const feed = await api.getHomeFeed()
        homeFeed.value = feed
        const allLoaded = new Set<string>(Object.keys(feed.latestReleases || {}))
        loadedFeedSources.value = allLoaded
        error.value = null
        useVerificationStore().waitForVerification('home-feed', feed.challenges || [], async () => {
          await fetchHomeFeed(true)
        })
      } catch (err: any) {
        if (!silent) {
          error.value = err.message || 'Impossible de charger le flux'
        }
        console.error('[useAnimeStore] fetchHomeFeed error:', err)
      } finally {
        isReleasesLoading.value = false
        isLoading.value = false
        feedPromise = null
      }
    })()
    return feedPromise
  }

  async function prefetchHomeInBackground() {
    await fetchHomeSummary()
  }

  async function search(query: string, source: string = 'all') {
    const sequence = ++searchSequence
    const verification = useVerificationStore()
    verification.clearPending('anime-search')
    searchChallenges.value = []
    searchWarnings.value = []
    searchQuery.value = query
    selectedSource.value = source
    if (!query.trim()) {
      searchResults.value = []
      isLoading.value = false
      error.value = null
      return
    }

    isLoading.value = true
    error.value = null
    try {
      const response = await api.searchAnimeDetailed(query, source)
      if (sequence !== searchSequence) return
      searchResults.value = response.results
      searchChallenges.value = response.challenges
      searchWarnings.value = response.errors
      verification.waitForVerification(
        'anime-search',
        [
          ...response.challenges,
          ...response.errors.flatMap((e) => (e.domain ? [{ domain: e.domain }] : [])),
        ],
        async () => {
          if (sequence === searchSequence) await search(query, source)
        },
      )
    } catch (err: any) {
      if (sequence !== searchSequence) return
      searchResults.value = []
      const challenge = challengeFromError(err)
      if (challenge) {
        searchChallenges.value = [challenge]
        verification.waitForVerification('anime-search', [challenge], async () => {
          if (sequence === searchSequence) await search(query, source)
        })
      }
      error.value = err.message || 'Erreur lors de la recherche'
      console.error('[useAnimeStore] search error:', err)
    } finally {
      if (sequence === searchSequence) isLoading.value = false
    }
  }

  async function refreshAnimeDetail(
    url: string,
    source: string = 'french-manga',
    options?: { silent?: boolean; expectedSequence?: number },
  ): Promise<{
    updated: boolean
    addedEpisodes?: number
    offline?: boolean
    challenge?: boolean
    cancelled?: boolean
    error?: string
    detail?: AnimeDetailResponse
  }> {
    const silent = Boolean(options?.silent)
    const sequence = options?.expectedSequence ?? ++detailSequence
    const verification = useVerificationStore()
    if (!silent) {
      verification.clearPending('anime-detail')
      detailChallenges.value = []
      if (!currentDetail.value) {
        isDetailLoading.value = true
        error.value = null
      }
    }
    isDetailRefreshing.value = true
    try {
      const fresh = await api.getAnimeDetail(url, source, { refresh: true })
      if (sequence !== detailSequence) return { updated: false, cancelled: true }
      const previousCount = currentDetail.value?.anime?.episodes?.length ?? 0
      const freshCount = fresh?.anime?.episodes?.length ?? 0
      const addedEpisodes = currentDetail.value ? Math.max(0, freshCount - previousCount) : 0
      currentDetail.value = fresh
      detailChallenges.value = []
      error.value = null
      isOfflineSnapshot.value = false
      _saveCachedDetail(url, source, fresh)
      return { updated: true, addedEpisodes, detail: fresh }
    } catch (err: any) {
      if (sequence !== detailSequence) return { updated: false, cancelled: true }
      const challenge = challengeFromError(err)
      if (currentDetail.value) {
        isOfflineSnapshot.value = true
        if (!silent && challenge) {
          detailChallenges.value = [challenge]
          verification.waitForVerification('anime-detail', [challenge], async () => {
            if (sequence === detailSequence) {
              await refreshAnimeDetail(url, source, { silent: false })
            }
          })
        }
        return {
          updated: false,
          offline: true,
          challenge: Boolean(challenge),
          error: err?.message || '',
        }
      }
      if (challenge) {
        detailChallenges.value = [challenge]
        verification.waitForVerification('anime-detail', [challenge], async () => {
          if (sequence === detailSequence) {
            await refreshAnimeDetail(url, source, { silent: false })
          }
        })
      }
      error.value = err?.message || "Impossible de charger la fiche de l'animé"
      console.error('[useAnimeStore] refreshAnimeDetail error:', err)
      return {
        updated: false,
        challenge: Boolean(challenge),
        error: err?.message || '',
      }
    } finally {
      if (sequence === detailSequence) {
        isDetailRefreshing.value = false
        isDetailLoading.value = false
      }
    }
  }

  async function fetchAnimeDetail(url: string, source: string = 'french-manga') {
    const sequence = ++detailSequence
    const verification = useVerificationStore()
    verification.clearPending('anime-detail')
    detailChallenges.value = []
    currentDetail.value = null
    isDetailLoading.value = true
    isDetailRefreshing.value = false
    isOfflineSnapshot.value = false
    error.value = null
    try {
      const res = await api.getAnimeDetail(url, source)
      if (sequence !== detailSequence) return
      currentDetail.value = res
      if (res) _saveCachedDetail(url, source, res)
      if (res?.fromCache) {
        if (typeof navigator !== 'undefined' && navigator.onLine === false) {
          isOfflineSnapshot.value = true
        } else {
          void refreshAnimeDetail(url, source, { silent: true, expectedSequence: sequence })
        }
      }
      return res
    } catch (err: any) {
      if (sequence !== detailSequence) return
      const challenge = challengeFromError(err)
      if (!challenge) {
        const localCached = _getCachedDetail(url, source)
        if (localCached) {
          currentDetail.value = { ...localCached, fromCache: true }
          isOfflineSnapshot.value = true
          error.value = null
          return currentDetail.value
        }
      }
      if (challenge) {
        detailChallenges.value = [challenge]
        verification.waitForVerification('anime-detail', [challenge], async () => {
          if (sequence === detailSequence) await fetchAnimeDetail(url, source)
        })
      }
      error.value = err.message || "Impossible de charger la fiche de l'animé"
      console.error('[useAnimeStore] fetchAnimeDetail error:', err)
    } finally {
      if (sequence === detailSequence) isDetailLoading.value = false
    }
  }

  function clearDetail() {
    detailSequence++
    useVerificationStore().clearPending('anime-detail')
    detailChallenges.value = []
    isDetailLoading.value = false
    isDetailRefreshing.value = false
    isOfflineSnapshot.value = false
    currentDetail.value = null
  }

  return {
    homeSummary,
    homeFeed,
    currentDetail,
    detailChallenges,
    searchResults,
    searchQuery,
    selectedSource,
    isSummaryLoading,
    isReleasesLoading,
    isLoading,
    isDetailLoading,
    isDetailRefreshing,
    isOfflineSnapshot,
    error,
    searchChallenges,
    searchWarnings,
    fetchHomeSummary,
    fetchHomeFeed,
    fetchHomeFeedForSource,
    loadedFeedSources,
    prefetchHomeInBackground,
    search,
    fetchAnimeDetail,
    refreshAnimeDetail,
    clearDetail,
  }
})
