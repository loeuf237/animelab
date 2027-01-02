import type {
  SubtitleProviderStatus,
  SubtitleSearchQuery,
  SubtitleSearchResult,
  SubtitleImport,
  SubtitleProvider,
  SubtitleSyncCapabilities,
  SubtitleTimingCorrection,
} from '@/types/subtitles'
import type { OutputProfile, OutputProfileCapability, OutputInventory } from '@/types'
import type { PlaybackOpen, PlaybackState, PlaybackCheckpoint, RecipeRevision } from '@/types/api'
import type {
  ErrorResponse,
  DownloadPreferences,
  ProxySettings,
  WatchProgress,
  ExtensionRepository,
  SourceSettingsResponse,
  SourcePreferences,
  NetworkOptions,
  VerificationMode,
  VerificationJob,
  VerificationResult,
  ExternalPlayerSettings,
  ExternalPlayerLaunchResponse,
  DeleteDownloadedEpisodeRequest,
  DeleteDownloadedEpisodeResponse,
} from '@/types/api'
import * as localeUtils from '@/utils/locale'

const { language, tx } = localeUtils

function resolveProblemMessage(problem?: ErrorResponse['problem'] | null, fallback = ''): string {
  if (!problem) return fallback
  const translateProblem = (
    localeUtils as {
      translateProblem?: (p: NonNullable<ErrorResponse['problem']>) => string
    }
  ).translateProblem
  if (typeof translateProblem === 'function') {
    return translateProblem(problem)
  }
  return tx(problem.messageKey)
}
import type {
  AppPreferences,
  StartupSnapshot,
  UpdateCheck,
  UpdateInstallStatus,
} from '@/types/startup'
import type {
  AndroidExtensionState,
  NativeExtension,
  NativePreference,
  ExtensionOperation,
} from '@/types/extensions'

export interface AndroidStorageState {
  android: boolean
  apiLevel: number
  mode: 'downloads' | 'directory'
  destination: string
  authorized: boolean
  selectionPending: boolean
  notificationsGranted: boolean
  storageChosen?: boolean
  apkInstallSupported?: boolean
  installAppsGranted?: boolean
  batteryUnrestricted?: boolean
  subtitleDestination?: string | null
  privateStorageBytes?: number
  reclaimableBytes?: number
  exportedPrivateCount?: number
  orphanedPrivateCount?: number
  stagedApkBytes?: number
  stagedApkCount?: number
  error: string | null
  exportError: string | null
}

export interface ProxyPoolSnapshot {
  automatic: boolean
  refreshing: boolean
  checking: boolean
  lastRefresh: number | null
  total: number
  healthy: number
  importedCount: number
  providers: {
    id: string
    name: string
    website: string
    count?: number
    status?: string
    error?: string
  }[]
  entries: {
    url: string
    provider: string
    country: string
    status?: string
    latencyMs?: number
    usable: boolean
  }[]
}
import type {
  AnimeDetailResponse,
  AnimeResult,
  DownloadTask,
  ExtensionSource,
  FavoriteItem,
  HistoryItem,
  HomeFeedResponse,
  HomeSummaryResponse,
  VideoStreamInfo,
  SearchResponse,
  CatalogueSource,
  CatalogueFilters,
  CataloguePage,
  AutoDownloadOptions,
  SubtitleTrack,
} from '@/types'

class ApiError extends Error {
  status: number
  data: ErrorResponse | null
  code: string | null
  i18nKey: string | null
  traceId: string | null

  constructor(
    message: string,
    status: number,
    data: ErrorResponse | null,
    traceId: string | null = null,
  ) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.data = data
    this.code = data?.problem?.code || data?.code || null
    this.i18nKey = data?.problem?.i18nKey || null
    this.traceId = data?.problem?.traceId || traceId
  }
}

async function parseErrorResponse(response: Response): Promise<never> {
  if (response.status === 401 && response.headers.get('X-AnimeLab-Shared') === '1') {
    window.location.replace('/auth/login')
  }
  const headerTraceId = response.headers.get('X-Request-ID') || null
  let errorDetail = response.statusText
  let data: ErrorResponse | null = null
  try {
    const raw: unknown = await response.json()
    data = raw && typeof raw === 'object' && !Array.isArray(raw) ? (raw as ErrorResponse) : null
    if (data?.problem) errorDetail = resolveProblemMessage(data.problem, errorDetail)
    else if (data && data.detail) {
      errorDetail = typeof data.detail === 'string' ? data.detail : JSON.stringify(data.detail)
    } else if (data && data.error) {
      errorDetail = typeof data.error === 'string' ? data.error : JSON.stringify(data.error)
    }
  } catch {
    // Body not JSON
  }
  throw new ApiError(errorDetail, response.status, data, headerTraceId)
}

function clientNetworkError(): ApiError {
  const problem: NonNullable<ErrorResponse['problem']> = {
    code: 'client_network_error',
    category: 'network',
    messageKey: 'La connexion au site a échoué. Réessayez.',
    i18nKey: 'errors.category.network',
    action: 'retry',
  }
  return new ApiError(resolveProblemMessage(problem), 0, { problem })
}

async function request<T>(endpoint: string, options: RequestInit = {}): Promise<T> {
  const headers = new Headers(options.headers || {})
  if (!headers.has('Content-Type') && !(options.body instanceof FormData)) {
    headers.set('Content-Type', 'application/json')
  }
  headers.set('Accept', 'application/json')
  headers.set('Accept-Language', language.value)

  const config: RequestInit = {
    ...options,
    headers,
  }

  let response: Response
  try {
    response = await fetch(endpoint, config)
  } catch (error) {
    if (error instanceof Error && error.name === 'AbortError') throw error
    throw clientNetworkError()
  }

  if (!response.ok) {
    return parseErrorResponse(response)
  }

  return response.json() as Promise<T>
}

export const api = {
  getStartup(signal?: AbortSignal) {
    return request<StartupSnapshot>('/api/app/startup', { signal })
  },
  saveAppPreferences(changes: Partial<AppPreferences>) {
    return request<AppPreferences>('/api/app/preferences', {
      method: 'PATCH',
      body: JSON.stringify(changes),
    })
  },
  checkApplicationUpdates(signal?: AbortSignal, refresh = false) {
    return request<UpdateCheck>('/api/app/updates' + (refresh ? '?refresh=true' : ''), { signal })
  },
  getUpdateInstallStatus(signal?: AbortSignal) {
    return request<UpdateInstallStatus>('/api/app/updates/install', { signal })
  },
  installApplicationUpdate(url?: string, targetFlavor?: 'full' | 'standard' | 'core') {
    const body: { url?: string; targetFlavor?: 'full' | 'standard' | 'core' } = {}
    if (url) body.url = url
    if (targetFlavor) body.targetFlavor = targetFlavor
    return request<UpdateInstallStatus>('/api/app/updates/install', {
      method: 'POST',
      body: JSON.stringify(body),
    })
  },
  applyApplicationUpdate() {
    return request<UpdateInstallStatus>('/api/app/updates/apply', {
      method: 'POST',
      body: JSON.stringify({}),
    })
  },
  cleanupApplicationUpdate() {
    return request<{
      ok: boolean
      removedPrivate: number
      removedExported: number
      removedOrphans: number
    }>('/api/app/updates/cleanup', {
      method: 'POST',
      body: JSON.stringify({}),
    })
  },
  saveDownloadDirectory(path: string) {
    return request<{ downloadDirectory: string }>('/api/app/directory', {
      method: 'POST',
      body: JSON.stringify({ path }),
    })
  },
  openPlaybackSession(body: PlaybackOpen, signal?: AbortSignal) {
    return request<PlaybackState>('/api/playback/session', {
      method: 'POST',
      body: JSON.stringify(body),
      signal,
    })
  },
  savePlaybackCheckpoint(body: PlaybackCheckpoint) {
    return request<{ success: boolean; accepted: boolean; reason?: string }>(
      '/api/playback/checkpoint',
      { method: 'POST', body: JSON.stringify(body), keepalive: true },
    )
  },
  getRecipeHistory(id: string | number) {
    return request<{ revisions: RecipeRevision[] }>(
      `/api/extensions/${encodeURIComponent(id)}/recipe-history`,
    )
  },
  restoreRecipe(id: string | number, revision: number) {
    return request<{ success: boolean }>(
      `/api/extensions/${encodeURIComponent(id)}/recipe-restore`,
      { method: 'POST', body: JSON.stringify({ revision }) },
    )
  },
  getDiagnostics() {
    return request<Record<string, unknown>>('/api/diagnostics/export')
  },
  reportClientError(payload: {
    kind: 'js_error' | 'unhandled_rejection' | 'vue_error' | 'android_crash' | 'manual'
    code: string
    component?: string
    route?: string
  }) {
    if (typeof fetch !== 'function') return Promise.resolve()
    return fetch('/api/diagnostics/report', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        Accept: 'application/json',
        'Accept-Language': language.value,
      },
      body: JSON.stringify(payload),
    }).catch(() => undefined)
  },

  getProxyPool() {
    return request<ProxyPoolSnapshot>('/api/network/proxy-pool')
  },
  refreshProxyPool() {
    return request<ProxyPoolSnapshot>('/api/network/proxy-pool/refresh', { method: 'POST' })
  },
  checkProxyPool() {
    return request<ProxyPoolSnapshot>('/api/network/proxy-pool/check', { method: 'POST' })
  },
  saveProxyPool(automatic: boolean) {
    return request<ProxyPoolSnapshot>('/api/network/proxy-pool/settings', {
      method: 'POST',
      body: JSON.stringify({ automatic }),
    })
  },
  importProxyPool(data: unknown) {
    return request<{ imported: number; pool: ProxyPoolSnapshot }>(
      '/api/network/proxy-pool/import',
      { method: 'POST', body: JSON.stringify(data) },
    )
  },
  clearImportedProxies() {
    return request<ProxyPoolSnapshot>('/api/network/proxy-pool/import', { method: 'DELETE' })
  },
  rotateSourceProxy(domain: string) {
    return request<{ success: boolean; domain: string; resumed: number }>(
      '/api/network/proxy-pool/rotate',
      { method: 'POST', body: JSON.stringify({ domain }) },
    )
  },
  getVerificationBrowserSettings() {
    return request<{
      chromiumPath: string
      headless: boolean
      persistSessions: boolean
      importBrowserCookies: boolean
      cookieSourceBrowser: string
      managed: boolean
    }>('/api/network/browser-settings')
  },
  saveVerificationBrowserSettings(values: {
    chromiumPath: string
    headless: boolean
    persistSessions?: boolean
    importBrowserCookies?: boolean
    cookieSourceBrowser?: string
  }) {
    return request<{
      chromiumPath: string
      headless: boolean
      persistSessions: boolean
      importBrowserCookies: boolean
      cookieSourceBrowser: string
      managed: boolean
    }>('/api/network/browser-settings', {
      method: 'POST',
      body: JSON.stringify(values),
    })
  },
  clearVerificationSessions() {
    return request<{ success: boolean; profileRemoved: boolean; cookiesCleared: number }>(
      '/api/network/verification/sessions/clear',
      { method: 'POST' },
    )
  },
  getCookieImportBrowsers() {
    return request<{
      available: boolean
      enabled: boolean
      selectedBrowser?: string
      browsers: Array<{
        id: string
        name: string
        available: boolean
        profiles?: Array<{ id: string; name: string }>
      }>
    }>('/api/network/cookie-import/browsers')
  },
  importCookiesFromBrowser(payload: { browser?: string; profile?: string; domain?: string } = {}) {
    return request<{
      success: boolean
      browser: string
      imported: number
      resumed?: number
      domains: string[]
    }>('/api/network/cookie-import/browser', {
      method: 'POST',
      body: JSON.stringify(payload),
    })
  },
  importCookiesFromFile(payload: { content: string; domain?: string }) {
    return request<{
      success: boolean
      imported: number
      resumed?: number
      domains: string[]
    }>('/api/network/cookie-import/file', {
      method: 'POST',
      body: JSON.stringify(payload),
    })
  },
  getVerificationStatus(id: string) {
    return request<{
      status: 'pending' | 'completed'
      domain: string
      resumed?: number
      sessionImported?: boolean
      accessVerified?: boolean
      error?: string
    }>(`/api/network/verification/${encodeURIComponent(id)}/status`)
  },
  getNetworkSessions() {
    return request<NetworkOptions>('/api/network/sessions')
  },
  recheckNetworkSource(domain: string) {
    return request<{ success: boolean; domain: string }>('/api/network/recheck', {
      method: 'POST',
      body: JSON.stringify({ domain }),
    })
  },
  startNetworkVerification(domain: string, browser: string, mode: VerificationMode | 'auto') {
    return request<VerificationJob>('/api/network/verification', {
      method: 'POST',
      body: JSON.stringify({ domain, browser, mode }),
    })
  },
  openWebView(url: string, browser = '', mode: VerificationMode | 'auto' = 'auto') {
    return request<VerificationJob>('/api/network/webview/open', {
      method: 'POST',
      body: JSON.stringify({ url, browser, mode }),
    })
  },
  completeNetworkVerification(id: string) {
    return request<VerificationResult>(
      `/api/network/verification/${encodeURIComponent(id)}/complete`,
      { method: 'POST' },
    )
  },
  cancelNetworkVerification(id: string) {
    return request<{ success: boolean }>(`/api/network/verification/${encodeURIComponent(id)}`, {
      method: 'DELETE',
    })
  },
  // --- Feed & Home ---
  async getHomeSummary(): Promise<HomeSummaryResponse> {
    return request<HomeSummaryResponse>('/api/home/summary')
  },

  async getHomeFeed(source?: string): Promise<HomeFeedResponse> {
    const clean = (source || '').trim()
    const query = clean ? `?source=${encodeURIComponent(clean)}` : ''
    return request<HomeFeedResponse>(`/api/home/feed${query}`)
  },

  async getLatestReleases(
    source?: string,
  ): Promise<{ source?: string; releases: AnimeResult[] } | Record<string, AnimeResult[]>> {
    const q = source ? `?source=${encodeURIComponent(source)}` : ''
    return request(`/api/releases/latest${q}`)
  },

  async getSourceFeed(
    sourceId: string,
    page: number = 1,
  ): Promise<{ source: string; releases: AnimeResult[]; page: number }> {
    return request(`/api/sources/${encodeURIComponent(sourceId)}/feed?page=${page}`)
  },

  // --- Search & Details ---
  async searchAnime(query: string, source: string = 'all'): Promise<AnimeResult[]> {
    const q = `?q=${encodeURIComponent(query)}&source=${encodeURIComponent(source)}`
    return request<AnimeResult[]>(`/api/search${q}`)
  },

  searchAnimeDetailed(query: string, source = 'all') {
    return request<SearchResponse>(
      `/api/search?${new URLSearchParams({ q: query, source, include_challenges: 'true' })}`,
    )
  },
  getSources() {
    return request<{ sources: CatalogueSource[] }>('/api/sources')
  },
  getCatalogueFilters(source: string) {
    return request<CatalogueFilters>(`/api/sources/${encodeURIComponent(source)}/filters`)
  },
  browseCatalogue(
    source: string,
    params: {
      mode: string
      q: string
      tags: string[]
      order: string
      cursor?: string
      nativeFilters?: import('@/types/extensions').NativeFilter[]
    },
    signal?: AbortSignal,
  ) {
    const query = new URLSearchParams({ mode: params.mode, q: params.q, order: params.order })
    params.tags.forEach((tag) => query.append('tags', tag))
    if (params.cursor) query.set('cursor', params.cursor)
    if (params.nativeFilters?.length)
      query.set('nativeFilters', JSON.stringify(params.nativeFilters))
    return request<CataloguePage>(`/api/sources/${encodeURIComponent(source)}/catalogue?${query}`, {
      signal,
    })
  },
  async browseCatalogueStream(
    source: string,
    params: {
      mode: string
      q: string
      tags: string[]
      order: string
      cursor?: string
      nativeFilters?: import('@/types/extensions').NativeFilter[]
    },
    options: {
      onItems: (items: AnimeResult[]) => void
      onMeta?: (meta: { totalEstimate?: number }) => void
      signal?: AbortSignal
    },
  ): Promise<{ nextCursor: string | null; queryScope: string }> {
    const query = new URLSearchParams({ mode: params.mode, q: params.q, order: params.order })
    params.tags.forEach((tag) => query.append('tags', tag))
    if (params.cursor) query.set('cursor', params.cursor)
    if (params.nativeFilters?.length)
      query.set('nativeFilters', JSON.stringify(params.nativeFilters))

    let response: Response
    try {
      response = await fetch(
        `/api/sources/${encodeURIComponent(source)}/catalogue/stream?${query}`,
        {
          headers: {
            Accept: 'application/x-ndjson, application/json',
            'Accept-Language': language.value,
          },
          signal: options.signal,
        },
      )
    } catch (error) {
      if (error instanceof Error && error.name === 'AbortError') throw error
      throw clientNetworkError()
    }

    const contentType = (response.headers.get('content-type') || '').toLowerCase()
    if (
      response.status === 404 ||
      response.status === 405 ||
      (response.ok && !contentType.includes('ndjson'))
    ) {
      await response.body?.cancel?.()
      const page = await this.browseCatalogue(source, params, options.signal)
      if (page.results?.length) options.onItems(page.results)
      return { nextCursor: page.nextCursor ?? null, queryScope: page.queryScope || 'catalogue' }
    }

    if (!response.ok) {
      return parseErrorResponse(response)
    }

    const reader = response.body?.getReader?.()
    if (!reader) {
      const page = await this.browseCatalogue(source, params, options.signal)
      if (page.results?.length) options.onItems(page.results)
      return { nextCursor: page.nextCursor ?? null, queryScope: page.queryScope || 'catalogue' }
    }

    let nextCursor: string | null = null
    let queryScope = 'catalogue'
    const decoder = new TextDecoder()
    let buffer = ''

    const handleLine = (line: string) => {
      const trimmed = line.trim()
      if (!trimmed) return
      const event = JSON.parse(trimmed) as {
        type?: string
        totalEstimate?: number
        items?: AnimeResult[]
        nextCursor?: string | null
        queryScope?: string
        status?: number
        error?: string
        problem?: ErrorResponse['problem']
      }
      if (event.type === 'meta') {
        options.onMeta?.({ totalEstimate: event.totalEstimate })
      } else if (event.type === 'items' && Array.isArray(event.items) && event.items.length) {
        options.onItems(event.items)
      } else if (event.type === 'done') {
        nextCursor = event.nextCursor ?? null
        queryScope = event.queryScope || 'catalogue'
      } else if (event.type === 'error') {
        const message = event.problem
          ? resolveProblemMessage(event.problem, event.error)
          : event.error
            ? tx(event.error)
            : resolveProblemMessage({
                code: 'catalog_unavailable',
                category: 'network',
                action: 'retry',
                i18nKey: 'ui.catalog_unavailable',
                messageKey: 'Catalogue indisponible.',
              })
        throw new ApiError(message, event.status || 502, event as ErrorResponse)
      }
    }

    while (true) {
      const { value, done } = await reader.read()
      if (done) break
      buffer += decoder.decode(value, { stream: true })
      const lines = buffer.split('\n')
      buffer = lines.pop() ?? ''
      for (const line of lines) {
        handleLine(line)
      }
    }
    buffer += decoder.decode()
    if (buffer.trim()) {
      handleLine(buffer)
    }
    return { nextCursor, queryScope }
  },

  async getAnimeDetail(
    url: string,
    source: string = '',
    options?: { refresh?: boolean; lang?: string },
  ): Promise<AnimeDetailResponse> {
    const search = new URLSearchParams()
    search.set('url', url)
    search.set('source', source)
    if (options?.refresh) search.set('refresh', 'true')
    const effectiveLang = (options?.lang || language.value || '').trim()
    if (effectiveLang) search.set('lang', effectiveLang)
    return request<AnimeDetailResponse>(`/api/anime/detail?${search.toString()}`)
  },

  // --- Library & Favorites ---
  async getFavorites(): Promise<FavoriteItem[]> {
    return request<FavoriteItem[]>('/api/favorites')
  },

  async addFavorite(
    payload: {
      url: string
      title: string
      imageUrl: string
      source: string
      autoDownload?: boolean
    } & AutoDownloadOptions,
  ): Promise<{ success: boolean; id: number; favorite: FavoriteItem }> {
    return request('/api/favorites', {
      method: 'POST',
      body: JSON.stringify(payload),
    })
  },

  async removeFavorite(url: string): Promise<{ success: boolean }> {
    return request('/api/favorites', {
      method: 'DELETE',
      body: JSON.stringify({ url }),
    })
  },

  async bulkRemoveFavorites(
    urls: string[],
    deleteDiskFiles = false,
  ): Promise<{
    success: boolean
    removedCount: number
    deletedFilesCount: number
    hiddenLocalUrls: string[]
  }> {
    return request('/api/favorites/bulk-remove', {
      method: 'POST',
      body: JSON.stringify({ urls, deleteDiskFiles }),
    })
  },

  async bulkMarkFavoritesWatched(
    urls: string[],
    watched: boolean,
  ): Promise<{
    success: boolean
    updatedSeries: number
    updatedEpisodes: number
  }> {
    return request('/api/favorites/bulk-watched', {
      method: 'POST',
      body: JSON.stringify({ urls, watched }),
    })
  },

  async uploadFavoriteCover(
    url: string,
    file: File,
  ): Promise<{
    success: boolean
    coverUrl: string
    hasCustomCover: boolean
    sizeBytes?: number
  }> {
    return request(`/api/favorites/cover?url=${encodeURIComponent(url)}`, {
      method: 'POST',
      headers: { 'Content-Type': file.type || 'application/octet-stream' },
      body: file,
    })
  },

  async resetFavoriteCover(url: string): Promise<{
    success: boolean
    coverUrl: string
    hasCustomCover: boolean
  }> {
    return request(`/api/favorites/cover?url=${encodeURIComponent(url)}`, {
      method: 'DELETE',
    })
  },

  async getLocalMediaInfo(taskId: string | number): Promise<import('@/types').MediaFileInfo> {
    return request(`/api/media/info/${encodeURIComponent(String(taskId))}`)
  },

  async toggleAutoDownload(
    url: string,
    autoDownload: boolean,
    options: AutoDownloadOptions = {},
  ): Promise<{ success: boolean; favorite: FavoriteItem }> {
    return request('/api/favorites/auto-download', {
      method: 'PATCH',
      body: JSON.stringify({ url, autoDownload, ...options }),
    })
  },

  async clearAllFavorites(): Promise<{ success: boolean }> {
    return request('/api/favorites/all', { method: 'DELETE' })
  },

  // --- Watch Progress ---
  async markEpisodeWatched(payload: {
    animeUrl: string
    animeName?: string
    episodeNumber: string | number
    version?: string
    watched: boolean
  }): Promise<{ success: boolean }> {
    return request('/api/progress/watched', {
      method: 'POST',
      body: JSON.stringify({
        animeUrl: payload.animeUrl,
        animeName: payload.animeName || '',
        episodeNumber: parseInt(String(payload.episodeNumber), 10) || 0,
        version: payload.version || '',
        watched: payload.watched,
      }),
    })
  },

  async getProgress(animeUrl: string): Promise<WatchProgress[]> {
    return request(`/api/progress?animeUrl=${encodeURIComponent(animeUrl)}`)
  },

  async getDownloadedEpisodes(animeUrl: string): Promise<string[]> {
    return request(`/api/progress/downloaded?animeUrl=${encodeURIComponent(animeUrl)}`)
  },

  // --- History ---
  async getHistory(animeName?: string): Promise<HistoryItem[]> {
    const q = animeName ? `?animeName=${encodeURIComponent(animeName)}` : ''
    return request(`/api/history${q}`)
  },

  async deleteHistoryEntry(taskId: string | number): Promise<{ success: boolean }> {
    return request(`/api/history/${taskId}`, { method: 'DELETE' })
  },

  async clearHistory(): Promise<{ success: boolean }> {
    return request('/api/history', { method: 'DELETE' })
  },

  // --- Downloads ---
  async getOutputProfiles(): Promise<OutputProfileCapability[]> {
    return request('/api/download/output-profiles')
  },
  async getSubtitleContext(taskId: string | number): Promise<{
    query: string
    season: number | null
    episode: number
    provider: SubtitleProviderStatus
    providers?: Partial<Record<SubtitleProvider, SubtitleProviderStatus>>
    video?: { fps: number | null; duration: number | null }
  }> {
    return request(`/api/download/${encodeURIComponent(taskId)}/subtitles/context`)
  },
  async configureSubtitleProvider(
    credentials: {
      apiKey?: string
      username: string
      password: string
      remember: boolean
    },
    provider: SubtitleProvider = 'opensubtitles',
  ): Promise<SubtitleProviderStatus> {
    return request(
      '/api/download/subtitle-provider' + (provider === 'subdl' ? '?provider=subdl' : ''),
      {
        method: 'PUT',
        body: JSON.stringify(credentials),
      },
    )
  },
  async forgetSubtitleProvider(
    provider: SubtitleProvider = 'opensubtitles',
  ): Promise<SubtitleProviderStatus> {
    return request(
      '/api/download/subtitle-provider' + (provider === 'subdl' ? '?provider=subdl' : ''),
      { method: 'DELETE' },
    )
  },
  async searchSubtitles(
    taskId: string | number,
    query: SubtitleSearchQuery,
  ): Promise<{
    results: SubtitleSearchResult[]
    page: number
    totalPages: number
    provider: SubtitleProviderStatus
    providers?: Partial<Record<SubtitleProvider, SubtitleProviderStatus>>
    errors?: { provider: SubtitleProvider; message: string }[]
  }> {
    return request(`/api/download/${encodeURIComponent(taskId)}/subtitles/search`, {
      method: 'POST',
      body: JSON.stringify(query),
    })
  },
  async uploadSubtitles(
    taskId: string | number,
    file: File,
    encoding: string,
  ): Promise<SubtitleImport> {
    return request(
      `/api/download/${encodeURIComponent(taskId)}/subtitles/import?filename=${encodeURIComponent(file.name)}&encoding=${encodeURIComponent(encoding)}`,
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/octet-stream' },
        body: await file.arrayBuffer(),
      },
    )
  },
  async previewProviderSubtitle(
    taskId: string | number,
    resultId: string,
  ): Promise<SubtitleImport> {
    return request(`/api/download/${encodeURIComponent(taskId)}/subtitles/provider-preview`, {
      method: 'POST',
      body: JSON.stringify({ resultId }),
    })
  },
  async attachSubtitle(
    taskId: string | number,
    selection: {
      importId: string
      entryId: string
      language: string
      label: string
      confirmedEpisode: boolean
    },
  ): Promise<{ trackId: string; duplicate: boolean }> {
    return request(`/api/download/${encodeURIComponent(taskId)}/subtitles/attach`, {
      method: 'POST',
      body: JSON.stringify(selection),
    })
  },
  async getOutputInventory(taskId: string | number): Promise<OutputInventory> {
    return request(`/api/download/${encodeURIComponent(taskId)}/media-inventory`)
  },
  async getSubtitleSyncCapabilities(): Promise<SubtitleSyncCapabilities> {
    return request('/api/download/subtitle-sync-capabilities')
  },
  async getSubtitleImport(taskId: string | number, importId: string): Promise<SubtitleImport> {
    return request(
      `/api/download/${encodeURIComponent(taskId)}/subtitles/imports/${encodeURIComponent(importId)}`,
    )
  },
  async correctSubtitle(
    taskId: string | number,
    body: SubtitleTimingCorrection,
  ): Promise<SubtitleImport> {
    return request(`/api/download/${encodeURIComponent(taskId)}/subtitles/transform`, {
      method: 'POST',
      body: JSON.stringify(body),
    })
  },
  async cancelSubtitleSync(taskId: string | number): Promise<{ cancelled: boolean }> {
    return request(`/api/download/${encodeURIComponent(taskId)}/subtitles/cancel-sync`, {
      method: 'POST',
    })
  },
  async restoreSubtitle(taskId: string | number, trackId: string): Promise<{ trackId: string }> {
    return request(
      `/api/download/${encodeURIComponent(taskId)}/subtitles/tracks/${encodeURIComponent(trackId)}/restore`,
      { method: 'POST' },
    )
  },
  async reprocessOutput(
    taskId: string | number,
    profile: OutputProfile,
  ): Promise<{ success: boolean }> {
    return request(`/api/download/${encodeURIComponent(taskId)}/output`, {
      method: 'POST',
      body: JSON.stringify(profile),
    })
  },
  async getDownloadTasks(): Promise<DownloadTask[]> {
    return request<DownloadTask[]>('/api/download/status')
  },

  async startEpisodeDownload(payload: {
    animeName: string
    episodeNumber: number | string
    version?: string
    animeUrl?: string
    url: string
    fileName?: string
    subtitleUrl?: string
    downloadSubtitles?: boolean
    outputProfile?: OutputProfile
    source?: string
    selectedServer?: string
    selectedQuality?: string
    scheduledTime?: string
    speedLimit?: number | string
  }): Promise<{ success: boolean; taskId?: number | string; message?: string }> {
    return request('/api/download', {
      method: 'POST',
      body: JSON.stringify({
        animeName: payload.animeName,
        episodeNumber: parseInt(String(payload.episodeNumber), 10) || 0,
        url: payload.url,
        version: payload.version || '',
        animeUrl: payload.animeUrl || '',
        fileName: payload.fileName,
        subtitleUrl: payload.subtitleUrl,
        downloadSubtitles: Boolean(payload.downloadSubtitles),
        outputProfile: payload.outputProfile,
        source: payload.source || '',
        selectedServer: payload.selectedServer,
        selectedQuality: payload.selectedQuality,
        scheduledTime: payload.scheduledTime,
        speedLimit: payload.speedLimit,
      }),
    })
  },

  async startBatchDownload(payload: {
    animeName: string
    source: string
    episodes: {
      number: number | string
      version?: string
      animeUrl?: string
      url: string
      title?: string
      fileName?: string
      subtitleUrl?: string
      downloadSubtitles?: boolean
      outputProfile?: OutputProfile
    }[]
    preferredServer?: string
    preferredQuality?: string
  }): Promise<{
    success: boolean
    count?: number
    started?: number
    queued?: number
    message?: string
  }> {
    return request('/api/download/batch', {
      method: 'POST',
      body: JSON.stringify(payload),
    })
  },

  async pauseDownload(taskId: number | string): Promise<{ success: boolean }> {
    return request(`/api/download/${taskId}/pause`, { method: 'POST' })
  },

  async resumeDownload(taskId: number | string): Promise<{ success: boolean }> {
    return request(`/api/download/${taskId}/resume`, { method: 'POST' })
  },

  async cancelDownload(taskId: number | string): Promise<{ success: boolean }> {
    return request(`/api/download/${taskId}`, { method: 'DELETE' })
  },

  async removeDownloadTask(taskId: number | string): Promise<{ success: boolean }> {
    return request(`/api/download/${taskId}/remove`, { method: 'DELETE' })
  },

  async redownloadTask(
    taskId: number | string,
  ): Promise<{ success: boolean; message?: string; task?: DownloadTask }> {
    return request(`/api/download/${taskId}/redownload`, { method: 'POST' })
  },

  async verifyTask(taskId: number | string): Promise<{
    success: boolean
    valid?: boolean
    status?: string
    duration?: number
    formattedDuration?: string
    formattedSize?: string
    error?: string
  }> {
    return request(`/api/download/${taskId}/verify`, { method: 'POST' })
  },

  async verifyAllTasks(): Promise<{
    success: boolean
    total?: number
    valid?: number
    invalid?: number
  }> {
    return request('/api/download/verify-all', { method: 'POST' })
  },

  async moveTaskToTop(taskId: number | string): Promise<{ success: boolean; moved?: boolean }> {
    return request(`/api/download/${taskId}/move-to-top`, { method: 'POST' })
  },

  async moveTaskToBottom(taskId: number | string): Promise<{ success: boolean; moved?: boolean }> {
    return request(`/api/download/${taskId}/move-to-bottom`, { method: 'POST' })
  },

  async moveSeriesToTop(
    animeName: string,
    source?: string | null,
  ): Promise<{ success: boolean; count?: number; message?: string }> {
    return request('/api/download/move-series-to-top', {
      method: 'POST',
      body: JSON.stringify({ animeName, ...(source ? { source } : {}) }),
    })
  },

  async moveSeriesToBottom(
    animeName: string,
    source?: string | null,
  ): Promise<{ success: boolean; count?: number; message?: string }> {
    return request('/api/download/move-series-to-bottom', {
      method: 'POST',
      body: JSON.stringify({ animeName, ...(source ? { source } : {}) }),
    })
  },

  async cancelSeries(
    animeName: string,
    source?: string | null,
  ): Promise<{ success: boolean; count?: number; message?: string }> {
    return request('/api/download/cancel-series', {
      method: 'POST',
      body: JSON.stringify({ animeName, ...(source ? { source } : {}) }),
    })
  },

  async moveSourceGroup(
    source: string,
    direction: 'up' | 'down',
  ): Promise<{ success: boolean; moved?: boolean }> {
    return request('/api/download/move-source-group', {
      method: 'POST',
      body: JSON.stringify({ source, direction }),
    })
  },

  async reorderTasks(orderedIds: (string | number)[]): Promise<{ success: boolean }> {
    return request('/api/download/reorder', {
      method: 'POST',
      body: JSON.stringify(orderedIds),
    })
  },

  async setTaskSpeedLimit(
    taskId: number | string,
    limitBytes: number,
  ): Promise<{ success: boolean }> {
    return request(`/api/download/${taskId}/speed-limit`, {
      method: 'POST',
      body: JSON.stringify({ limit: limitBytes }),
    })
  },

  async pauseAllDownloads(): Promise<{ success: boolean }> {
    return request('/api/download/pause-all', { method: 'POST' })
  },

  async resumeAllDownloads(): Promise<{ success: boolean }> {
    return request('/api/download/resume-all', { method: 'POST' })
  },

  async cancelAllDownloads(): Promise<{ success: boolean }> {
    return request('/api/download/cancel-all', { method: 'POST' })
  },

  async cleanCompletedDownloads(): Promise<{ success: boolean }> {
    return request('/api/download/clean', { method: 'POST' })
  },

  // --- Settings ---
  async getDownloadSettings(): Promise<DownloadPreferences> {
    return request('/api/download/settings')
  },

  async saveDownloadSettings(
    settings: Partial<DownloadPreferences>,
  ): Promise<{ success: boolean; message: string }> {
    return request('/api/download/settings', {
      method: 'POST',
      body: JSON.stringify(settings),
    })
  },

  async getProxySettings(): Promise<ProxySettings> {
    return request('/api/proxy/settings')
  },

  async saveProxySettings(
    settings: ProxySettings,
  ): Promise<{ success: boolean; settings: ProxySettings }> {
    return request('/api/proxy/settings', {
      method: 'POST',
      body: JSON.stringify(settings),
    })
  },

  async testProxy(
    proxyUrl?: string,
    settings?: ProxySettings,
  ): Promise<{ success: boolean; latencyMs?: number; ip?: string; error?: string }> {
    return request('/api/proxy/test', {
      method: 'POST',
      body: JSON.stringify({ proxyUrl: proxyUrl || '', settings }),
    })
  },

  async getSourcesSettings(): Promise<SourceSettingsResponse> {
    return request('/api/sources/settings')
  },

  async getSourceSettings(sourceId: string): Promise<{
    success: boolean
    sourceId: string
    settings: Record<string, unknown>
    capabilities?: {
      supportedVoices?: string[]
      supportedServers?: string[]
      supportedQualities?: string[]
      supportsCustomBaseUrl?: boolean
    }
  }> {
    return request(`/api/sources/settings/${encodeURIComponent(sourceId)}`)
  },

  async saveSourcesSettings(
    sourceId: string,
    settings: SourcePreferences & Record<string, unknown>,
  ): Promise<{ success: boolean; sourceId: string; settings: SourcePreferences }> {
    return request(`/api/sources/settings/${encodeURIComponent(sourceId)}`, {
      method: 'POST',
      body: JSON.stringify(settings),
    })
  },

  async getStorageInfo(): Promise<{
    totalBytes: number | null
    usedBytes: number | null
    freeBytes: number | null
    usedPercent: number | null
    downloadDir: string
    native?: AndroidStorageState | null
  }> {
    return request('/api/system/storage')
  },
  getAndroidStorage() {
    return request<AndroidStorageState | null>('/api/system/android/storage')
  },
  androidStorageAction(action: string) {
    return request<AndroidStorageState>('/api/system/android/storage', {
      method: 'POST',
      body: JSON.stringify({ action }),
    })
  },
  androidCleanupPrivateStorage() {
    return request<{
      success: boolean
      freedBytes: number
      removedFiles: number
      storage?: AndroidStorageState | null
    }>('/api/system/android/storage/cleanup', { method: 'POST' })
  },
  exportAndroidDownload(taskId: string) {
    return request<{ success: boolean; destination: string; task: DownloadTask }>(
      '/api/system/android/export',
      { method: 'POST', body: JSON.stringify({ taskId }) },
    )
  },

  // --- i18n ---
  async getTranslations(lang?: string): Promise<{
    language: string
    supported: string[]
    contributeUrl?: string
    languages?: {
      code: string
      nativeName: string
      dir: 'ltr' | 'rtl'
      fallback: string[]
      tier: 'official' | 'community'
      completion?: number
    }[]
    translations: Record<string, string>
    all?: Record<string, Record<string, string>>
  }> {
    const q = lang ? `?lang=${encodeURIComponent(lang)}` : ''
    return request(`/api/i18n${q}`)
  },

  async setLanguage(language: string): Promise<{ success: boolean; language: string }> {
    return request('/api/i18n/set-language', {
      method: 'POST',
      body: JSON.stringify({ language }),
    })
  },

  // --- Streaming & Media Resolution ---
  async getLocalSubtitles(taskId: string | number): Promise<SubtitleTrack[]> {
    return request(`/api/media/subtitles/${encodeURIComponent(taskId)}`)
  },

  async getLocalMediaTracks(
    taskId: string | number,
  ): Promise<import('@/types/api').LocalMediaTracksResponse> {
    return request(`/api/media/tracks/${encodeURIComponent(taskId)}`)
  },

  async resolveVideoStream(params: {
    animeName: string
    episodeNumber: number | string
    episodeUrl: string
    animeUrl?: string
    version?: string
    source?: string
    server?: string
    quality?: string
    taskId?: string | number | null
  }): Promise<VideoStreamInfo> {
    const search = new URLSearchParams()
    search.set('animeName', params.animeName)
    search.set('episodeNumber', String(params.episodeNumber))
    search.set('episodeUrl', params.episodeUrl)
    if (params.animeUrl) search.set('animeUrl', params.animeUrl)
    if (params.version) search.set('version', params.version)
    if (params.source) search.set('source', params.source)
    if (params.server && params.server !== 'auto') search.set('server', params.server)
    if (params.quality && params.quality !== 'auto') search.set('quality', params.quality)
    if (params.taskId != null && String(params.taskId).trim() !== '') {
      search.set('taskId', String(params.taskId))
    }
    return request<VideoStreamInfo>(`/api/media/stream/resolve?${search.toString()}`)
  },

  async getExternalPlayerSettings(): Promise<ExternalPlayerSettings> {
    return request('/api/media/external-player/settings')
  },

  async saveExternalPlayerSettings(payload: {
    preset: ExternalPlayerSettings['preset']
    customPath?: string
    preferExternal?: boolean
  }): Promise<ExternalPlayerSettings> {
    return request('/api/media/external-player/settings', {
      method: 'POST',
      body: JSON.stringify(payload),
    })
  },

  async launchExternalPlayer(payload: {
    taskId?: string | null
    streamUrl?: string | null
    isHls?: boolean
    title?: string
    subtitles?: SubtitleTrack[]
  }): Promise<ExternalPlayerLaunchResponse> {
    return request('/api/media/external-player/launch', {
      method: 'POST',
      body: JSON.stringify(payload),
    })
  },

  async getEpisodeServers(
    episodeUrl: string,
    source: string,
  ): Promise<{ servers: string[]; qualities?: string[] }> {
    const search = new URLSearchParams()
    search.set('url', episodeUrl)
    search.set('source', source)
    return request(`/api/episode/servers?${search.toString()}`)
  },

  async getEpisodeSize(
    episodeUrl: string,
    source: string,
    server?: string,
  ): Promise<{ size: number; formattedSize: string }> {
    const search = new URLSearchParams()
    search.set('url', episodeUrl)
    search.set('source', source)
    if (server) search.set('server', server)
    return request(`/api/episode/size?${search.toString()}`)
  },

  // --- Extensions ---
  async desktopJvmStatus(refresh = false): Promise<import('@/types/extensions').DesktopJvmStatus> {
    return request(`/api/extensions/desktop-jvm/status${refresh ? '?refresh=true' : ''}`)
  },
  async installDesktopJvm(
    mode: 'auto' | 'bridge' | 'full' = 'auto',
  ): Promise<import('@/types/extensions').DesktopJvmStatus> {
    return request('/api/extensions/desktop-jvm/install', {
      method: 'POST',
      body: JSON.stringify({ mode }),
    })
  },
  async cancelDesktopJvmInstall(): Promise<import('@/types/extensions').DesktopJvmStatus> {
    return request('/api/extensions/desktop-jvm/cancel', { method: 'POST' })
  },
  async uninstallDesktopJvm(): Promise<import('@/types/extensions').DesktopJvmStatus> {
    return request('/api/extensions/desktop-jvm', { method: 'DELETE' })
  },
  async androidExtensions(): Promise<AndroidExtensionState> {
    return request('/api/extensions/android')
  },
  async setExtensionSourceAlias(alias: string, sourceKey: string) {
    return request('/api/extensions/source-aliases', {
      method: 'POST',
      body: JSON.stringify({ alias, source_key: sourceKey }),
    })
  },
  async trustAndroidExtension(extension: NativeExtension): Promise<unknown> {
    return request(`/api/extensions/android/${encodeURIComponent(extension.pkg)}/trust`, {
      method: 'POST',
      body: JSON.stringify({
        approved: true,
        signer: extension.signer,
        versionCode: extension.versionCode,
      }),
    })
  },
  async revokeAndroidExtension(pkg: string): Promise<unknown> {
    return request(`/api/extensions/android/${encodeURIComponent(pkg)}/revoke`, { method: 'POST' })
  },
  async uninstallAndroidExtension(pkg: string): Promise<unknown> {
    return request(`/api/extensions/android/${encodeURIComponent(pkg)}`, { method: 'DELETE' })
  },
  async cancelAndroidInstallation(id: string): Promise<unknown> {
    return request(`/api/extensions/android/operations/${encodeURIComponent(id)}/cancel`, {
      method: 'POST',
    })
  },
  async confirmAndroidOperation(id: string): Promise<{ operation: ExtensionOperation }> {
    return request(`/api/extensions/android/operations/${encodeURIComponent(id)}/confirm`, {
      method: 'POST',
    })
  },
  async importAndroidAPK(file: File): Promise<{ operation: ExtensionOperation }> {
    return request('/api/extensions/android/install-apk', {
      method: 'POST',
      headers: { 'Content-Type': 'application/octet-stream' },
      body: file,
    })
  },
  async androidSource<T = NativePreference[]>(
    id: string,
    operation: string,
    payload: unknown = {},
  ): Promise<{ result: T }> {
    return request(
      `/api/extensions/android/sources/${encodeURIComponent(id)}/${encodeURIComponent(operation)}`,
      { method: 'POST', body: JSON.stringify(payload) },
    )
  },
  async extensionRepositories(): Promise<{ repositories: ExtensionRepository[] }> {
    return request('/api/extensions/repositories')
  },
  async setExtensionRepository(id: number, enabled: boolean): Promise<unknown> {
    return request(`/api/extensions/repositories/${id}`, {
      method: 'PUT',
      body: JSON.stringify({ enabled }),
    })
  },
  async deleteExtensionRepository(id: number): Promise<unknown> {
    return request(`/api/extensions/repositories/${id}`, {
      method: 'DELETE',
    })
  },
  async approveExtensionRepositoryKey(id: number, fingerprint: string): Promise<unknown> {
    return request(`/api/extensions/repositories/${id}/approve-key`, {
      method: 'POST',
      body: JSON.stringify({ approved: true, fingerprint }),
    })
  },
  async getExtensions(
    q?: string,
    lang?: string,
  ): Promise<{
    active_repo?: ExtensionRepository | null
    count?: number
    updates_count?: number
    extensions?: ExtensionSource[]
    installed?: ExtensionSource[]
  }> {
    const params = new URLSearchParams()
    if (q) params.set('q', q)
    if (lang && lang !== 'all') params.set('lang', lang)
    const qs = params.toString() ? `?${params.toString()}` : ''
    return request(`/api/extensions/list${qs}`)
  },

  async toggleExtension(
    extId: number | string,
    enabled: boolean,
  ): Promise<{ success: boolean; is_enabled?: boolean; pending?: boolean; message?: string }> {
    const numId = typeof extId === 'number' ? extId : parseInt(String(extId), 10)
    return request(`/api/extensions/${isNaN(numId) ? extId : numId}/toggle`, {
      method: 'POST',
      body: JSON.stringify({ enabled }),
    })
  },

  async configureExtension(
    id: number | string,
    recipe: Record<string, unknown>,
  ): Promise<{ success: boolean }> {
    return request(`/api/extensions/${id}/recipe`, { method: 'PUT', body: JSON.stringify(recipe) })
  },
  async diagnoseExtension(
    id: number | string,
  ): Promise<{ success: boolean; count: number; message: string }> {
    return request(`/api/extensions/${id}/diagnose`, { method: 'POST' })
  },
  async refreshExtensions(): Promise<{ success: boolean }> {
    return request('/api/extensions/refresh', { method: 'POST' })
  },
  async checkExtensionUpdates(): Promise<{
    success: boolean
    count?: number
    updates?: {
      id: number | string
      pkg: string
      name: string
      installed_version?: string
      available_version?: string
    }[]
    message?: string
  }> {
    return request('/api/extensions/check-updates', { method: 'POST' })
  },
  async updateExtension(id: number | string): Promise<{
    success: boolean
    id?: number | string
    version?: string
    installed_version?: string
    available_version?: string
    has_update?: boolean
    message?: string
  }> {
    return request(`/api/extensions/${encodeURIComponent(id)}/update`, { method: 'POST' })
  },
  async updateAllExtensions(): Promise<{
    success: boolean
    count?: number
    updated_ids?: (number | string)[]
    pending_ids?: (number | string)[]
    failed?: { id: number | string; code: string }[]
    message?: string
  }> {
    return request('/api/extensions/update-all', { method: 'POST' })
  },
  async recompileExtension(id: number | string): Promise<{
    success: boolean
    id?: number | string
    message?: string
  }> {
    return request(`/api/extensions/${encodeURIComponent(id)}/recompile`, { method: 'POST' })
  },
  async importExtensionRepo(
    url: string,
  ): Promise<{ success: boolean; repo_name?: string; count?: number }> {
    return request('/api/extensions/import-repo', {
      method: 'POST',
      body: JSON.stringify({ url }),
    })
  },

  async getSeanimeExtensions(
    params: {
      repoId?: number
      extType?: string
      installedOnly?: boolean
      supportedOnly?: boolean
      search?: string
    } = {},
  ): Promise<import('@/types/extensions').SeanimeCatalogResponse> {
    const qs = new URLSearchParams()
    if (params.repoId !== undefined) qs.set('repo_id', String(params.repoId))
    if (params.extType) qs.set('ext_type', params.extType)
    if (params.installedOnly) qs.set('installed_only', 'true')
    if (params.supportedOnly) qs.set('supported_only', 'true')
    if (params.search?.trim()) qs.set('search', params.search.trim())
    const suffix = qs.toString() ? `?${qs.toString()}` : ''
    return request(`/api/extensions/seanime${suffix}`)
  },

  async getSeanimeRepositories(): Promise<{
    repositories: import('@/types/extensions').SeanimeRepository[]
  }> {
    return request('/api/extensions/seanime/repositories')
  },

  async importSeanimeRepository(
    url: string,
    name?: string,
  ): Promise<{
    repo: import('@/types/extensions').SeanimeRepository
    count: number
    executable_count: number
    warnings: string[]
  }> {
    return request('/api/extensions/seanime/repositories', {
      method: 'POST',
      body: JSON.stringify({ url, name: name || null }),
    })
  },

  async toggleSeanimeRepository(
    repoId: number,
    enabled: boolean,
  ): Promise<import('@/types/extensions').SeanimeRepository> {
    return request(`/api/extensions/seanime/repositories/${repoId}/toggle`, {
      method: 'POST',
      body: JSON.stringify({ enabled }),
    })
  },

  async deleteSeanimeRepository(repoId: number): Promise<{ success: boolean }> {
    return request(`/api/extensions/seanime/repositories/${repoId}`, {
      method: 'DELETE',
    })
  },

  async refreshSeanimeRepositories(repoId?: number): Promise<{
    refreshed: unknown[]
    errors: { repo_id: number; url: string; error: string }[]
  }> {
    const qs = repoId !== undefined ? `?repo_id=${repoId}` : ''
    return request(`/api/extensions/seanime/refresh${qs}`, { method: 'POST' })
  },

  async installSeanimeManifest(
    manifestUrl: string,
    enable = true,
  ): Promise<import('@/types/extensions').SeanimeExtension> {
    return request('/api/extensions/seanime/install-manifest', {
      method: 'POST',
      body: JSON.stringify({ manifest_url: manifestUrl, enable }),
    })
  },

  async installSeanimeExtension(
    extId: string,
    options: { repoId?: number; enable?: boolean } = {},
  ): Promise<import('@/types/extensions').SeanimeExtension> {
    return request(`/api/extensions/seanime/${encodeURIComponent(extId)}/install`, {
      method: 'POST',
      body: JSON.stringify({ repo_id: options.repoId ?? null, enable: options.enable ?? true }),
    })
  },

  async toggleSeanimeExtension(
    extId: string,
    enabled: boolean,
  ): Promise<import('@/types/extensions').SeanimeExtension> {
    return request(`/api/extensions/seanime/${encodeURIComponent(extId)}/toggle`, {
      method: 'POST',
      body: JSON.stringify({ enabled }),
    })
  },

  async uninstallSeanimeExtension(
    extId: string,
  ): Promise<import('@/types/extensions').SeanimeExtension> {
    return request(`/api/extensions/seanime/${encodeURIComponent(extId)}`, {
      method: 'DELETE',
    })
  },

  async checkSeanimeUpdates(): Promise<{
    updates: import('@/types/extensions').SeanimeExtension[]
    count: number
  }> {
    return request('/api/extensions/seanime/check-updates', { method: 'POST' })
  },

  async updateSeanimeExtension(
    extId: string,
  ): Promise<import('@/types/extensions').SeanimeExtension> {
    return request(`/api/extensions/seanime/${encodeURIComponent(extId)}/update`, {
      method: 'POST',
    })
  },

  async updateAllSeanimeExtensions(): Promise<{
    updated: import('@/types/extensions').SeanimeExtension[]
    errors: { ext_id: string; error: string }[]
  }> {
    return request('/api/extensions/seanime/update-all', { method: 'POST' })
  },

  async getSeanimeExtensionConfig(
    extId: string,
  ): Promise<import('@/types/extensions').SeanimeConfigResponse> {
    return request(`/api/extensions/seanime/${encodeURIComponent(extId)}/config`)
  },

  async saveSeanimeExtensionConfig(
    extId: string,
    values: Record<string, string>,
  ): Promise<import('@/types/extensions').SeanimeConfigResponse> {
    return request(`/api/extensions/seanime/${encodeURIComponent(extId)}/config`, {
      method: 'PUT',
      body: JSON.stringify({ values }),
    })
  },

  async diagnoseSeanimeExtension(
    extId: string,
    query = 'naruto',
  ): Promise<import('@/types/extensions').SeanimeDiagnoseResult> {
    return request(`/api/extensions/seanime/${encodeURIComponent(extId)}/diagnose`, {
      method: 'POST',
      body: JSON.stringify({ query }),
    })
  },

  async deleteDownloadedEpisode(
    payload: DeleteDownloadedEpisodeRequest,
  ): Promise<DeleteDownloadedEpisodeResponse> {
    return request('/api/media/downloaded/delete', {
      method: 'POST',
      body: JSON.stringify(payload),
    })
  },

  // --- Native Versioned Source & Extractor Plugins ---
  async getNativePlugins(): Promise<import('@/types/extensions').NativePluginCatalogResponse> {
    return request('/api/extensions/native')
  },

  async addNativePluginRepo(payload: {
    url: string
    name?: string
    publicKeyPem?: string
  }): Promise<{
    repositories: import('@/types/extensions').NativePluginRepository[]
    plugins?: import('@/types/extensions').NativePluginInfo[]
    installedExtractors?: import('@/types/extensions').NativePluginInfo[]
    errors?: Array<{ url?: string; id?: string; error: string }>
  }> {
    return request('/api/extensions/native/repositories', {
      method: 'POST',
      body: JSON.stringify(payload),
    })
  },

  async removeNativePluginRepo(
    url: string,
  ): Promise<import('@/types/extensions').NativePluginCatalogResponse> {
    return request(`/api/extensions/native/repositories?url=${encodeURIComponent(url)}`, {
      method: 'DELETE',
    })
  },

  async refreshNativePlugins(): Promise<import('@/types/extensions').NativePluginCatalogResponse> {
    return request('/api/extensions/native/refresh', { method: 'POST' })
  },

  async getNativeAutoUpdateStatus(): Promise<
    import('@/types/extensions').NativePluginAutoUpdateStatus
  > {
    return request('/api/extensions/native/auto-update')
  },

  async updateNativeAutoUpdate(payload: {
    enabled?: boolean
    runNow?: boolean
  }): Promise<import('@/types/extensions').NativePluginAutoUpdateStatus> {
    return request('/api/extensions/native/auto-update', {
      method: 'POST',
      body: JSON.stringify(payload),
    })
  },

  async installNativePlugin(
    pluginId: string,
  ): Promise<import('@/types/extensions').NativePluginInfo> {
    return request(`/api/extensions/native/${encodeURIComponent(pluginId)}/install`, {
      method: 'POST',
    })
  },

  async importLocalPlugin(payload: {
    format: 'json' | 'python'
    content: string
    filename?: string
    manifest?: Record<string, unknown>
  }): Promise<import('@/types/extensions').NativePluginInfo> {
    return request('/api/extensions/native/import', {
      method: 'POST',
      body: JSON.stringify(payload),
    })
  },

  async trustNativePlugin(
    pluginId: string,
    sha256: string,
  ): Promise<import('@/types/extensions').NativePluginInfo> {
    return request(`/api/extensions/native/${encodeURIComponent(pluginId)}/trust`, {
      method: 'POST',
      body: JSON.stringify({ sha256 }),
    })
  },

  async rollbackNativePlugin(
    pluginId: string,
  ): Promise<import('@/types/extensions').NativePluginInfo> {
    return request(`/api/extensions/native/${encodeURIComponent(pluginId)}/rollback`, {
      method: 'POST',
    })
  },

  async deleteNativePlugin(pluginId: string): Promise<{ deleted: boolean; id: string }> {
    return request(`/api/extensions/native/${encodeURIComponent(pluginId)}`, { method: 'DELETE' })
  },

  async diagnoseNativePlugin(
    pluginId: string,
    query = 'naruto',
  ): Promise<import('@/types/extensions').NativePluginDiagnoseResult> {
    return request(`/api/extensions/native/${encodeURIComponent(pluginId)}/diagnose`, {
      method: 'POST',
      body: JSON.stringify({ query }),
    })
  },

  async toggleNativePlugin(
    pluginId: string,
    enabled: boolean,
  ): Promise<import('@/types/extensions').NativePluginInfo> {
    return request(`/api/extensions/native/${encodeURIComponent(pluginId)}/toggle`, {
      method: 'POST',
      body: JSON.stringify({ enabled }),
    })
  },

  async exportFullBackup(): Promise<Record<string, unknown>> {
    return request('/api/system/backup/export')
  },

  async importFullBackup(
    file: File,
    mode: 'merge' | 'replace' = 'merge',
  ): Promise<{
    success: boolean
    format: string
    mode: string
    favoritesImported: number
    watchProgressImported: number
    playbackProgressImported: number
    repositoriesImported: number
    preferencesUpdated: boolean
    warnings: string[]
  }> {
    return request(`/api/system/backup/import?mode=${encodeURIComponent(mode)}`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/octet-stream' },
      body: await file.arrayBuffer(),
    })
  },

  async getLocalWatchFolders(): Promise<{
    success: boolean
    editable: boolean
    hiddenCount?: number
    folders: {
      id: string
      path: string
      kind?: 'path' | 'saf'
      label: string
      addedAt?: string
      lastScannedAt?: string | null
      seriesCount?: number
      episodeCount?: number
      error?: string | null
    }[]
  }> {
    return request('/api/system/local-folders')
  },

  async restoreHiddenLocalSeries(urls?: string[]): Promise<{
    success: boolean
    remainingHiddenCount: number
    scan: { seriesCount: number; episodeCount: number }
  }> {
    return request('/api/system/local-folders/restore-hidden', {
      method: 'POST',
      body: JSON.stringify(urls && urls.length ? { urls } : {}),
    })
  },

  async addLocalWatchFolder(
    path: string,
    label = '',
  ): Promise<{
    success: boolean
    folder: { id: string; path: string; label: string; seriesCount?: number; episodeCount?: number }
    scan: { seriesCount: number; episodeCount: number }
  }> {
    return request('/api/system/local-folders', {
      method: 'POST',
      body: JSON.stringify({ path, label }),
    })
  },

  async removeLocalWatchFolder(
    folderId: string,
  ): Promise<{ success: boolean; removed: boolean; id: string }> {
    return request(`/api/system/local-folders/${encodeURIComponent(folderId)}`, {
      method: 'DELETE',
    })
  },

  async scanLocalWatchFolders(): Promise<{
    success: boolean
    foldersScanned: number
    seriesCount: number
    episodeCount: number
    enrichmentStarted?: boolean
  }> {
    return request('/api/system/local-folders/scan', { method: 'POST' })
  },

  async browseLocalWatchDirectories(path = ''): Promise<{
    success: boolean
    currentPath: string
    parentPath: string | null
    directories: { name: string; path: string }[]
  }> {
    const qs = path ? `?path=${encodeURIComponent(path)}` : ''
    return request(`/api/system/local-folders/browse${qs}`)
  },

  async triggerLocalMetadataEnrichment(opts?: { seriesUrl?: string; force?: boolean }): Promise<{
    success: boolean
    started: boolean
    status: {
      running: boolean
      processed: number
      total: number
      matched: number
      unmatched: number
      offline: boolean
    }
  }> {
    return request('/api/system/local-folders/enrich', {
      method: 'POST',
      body: JSON.stringify(opts || {}),
    })
  },

  async getLocalMetadataEnrichmentStatus(): Promise<{
    success: boolean
    running: boolean
    processed: number
    total: number
    matched: number
    unmatched: number
    offline: boolean
    updatedAt?: string | null
  }> {
    return request('/api/system/local-folders/enrich/status')
  },

  async searchLocalMetadata(
    query: string,
    season = 1,
  ): Promise<{
    success: boolean
    results: import('@/types').LocalMetadataCandidate[]
  }> {
    return request(
      `/api/system/local-metadata/search?q=${encodeURIComponent(query)}&season=${encodeURIComponent(String(season))}`,
    )
  },

  async updateLocalMetadata(
    seriesUrl: string,
    action: 'apply' | 'reset' | 'auto',
    candidate?: import('@/types').LocalMetadataCandidate | null,
  ): Promise<{
    success: boolean
    metadata: Record<string, unknown>
    detail?: import('@/types').AnimeDetailResponse | null
  }> {
    return request('/api/system/local-metadata', {
      method: 'PUT',
      body: JSON.stringify({
        seriesUrl,
        action,
        candidate: candidate ?? null,
      }),
    })
  },

  async enrichAnimeMetadata(params: {
    url: string
    source?: string
    title?: string
    lang?: string
    episodeCount?: number
    force?: boolean
  }): Promise<import('@/types').UniversalMetadataEnrichResponse> {
    const search = new URLSearchParams()
    search.set('url', params.url)
    if (params.source) search.set('source', params.source)
    if (params.title) search.set('title', params.title)
    const langVal = (params.lang || language.value || '').trim()
    if (langVal) search.set('lang', langVal)
    if (params.episodeCount && params.episodeCount > 0) {
      search.set('episodeCount', String(params.episodeCount))
    }
    if (params.force) search.set('force', 'true')
    return request(`/api/anime/metadata/enrich?${search.toString()}`)
  },

  async searchUniversalMetadata(
    query: string,
    season = 1,
    lang?: string,
  ): Promise<{
    success: boolean
    results: import('@/types').LocalMetadataCandidate[]
  }> {
    const search = new URLSearchParams()
    search.set('q', query)
    search.set('season', String(season))
    const langVal = (lang || language.value || '').trim()
    if (langVal) search.set('lang', langVal)
    return request(`/api/anime/metadata/search?${search.toString()}`)
  },

  async overrideUniversalMetadata(payload: {
    seriesUrl: string
    source?: string
    rawTitle?: string
    action: 'apply' | 'reset' | 'auto'
    candidate?: import('@/types').LocalMetadataCandidate | null
    lang?: string
  }): Promise<import('@/types').UniversalMetadataEnrichResponse> {
    return request('/api/anime/metadata/override', {
      method: 'PUT',
      body: JSON.stringify({
        seriesUrl: payload.seriesUrl,
        source: payload.source || '',
        rawTitle: payload.rawTitle || '',
        action: payload.action,
        candidate: payload.candidate ?? null,
        lang: (payload.lang || language.value || '').trim(),
      }),
    })
  },

  async getMetadataSettings(): Promise<import('@/types').MetadataEnrichmentSettings> {
    return request('/api/system/metadata-settings')
  },

  async updateMetadataSettings(patch: {
    enabled?: boolean
    tmdbApiKey?: string | null
    preferredLanguage?: string
    antiSpoiler?: boolean
  }): Promise<import('@/types').MetadataEnrichmentSettings> {
    return request('/api/system/metadata-settings', {
      method: 'PUT',
      body: JSON.stringify(patch),
    })
  },
}

export { ApiError }
