export interface OutputTrackSelection {
  trackId: string
  offsetSeconds: number
  default: boolean
  forced: boolean
  required: boolean
}
export interface OutputMediaTrack {
  id: string
  kind: 'video' | 'audio' | 'subtitle' | 'font'
  lang: string
  label: string
  format: string
  automatic: boolean
  default: boolean
  forced: boolean
  embedded: boolean
  local?: boolean
  canRestore?: boolean
}
export interface OutputInventory {
  tracks: OutputMediaTrack[]
  outputProfile: OutputProfile
  profiles: OutputProfileCapability[]
  warnings: string[]
  duration: string | number | null
}
export interface OutputProfile {
  version: 1
  mode: 'ORIGINAL' | 'SIDECAR' | 'MKV_SOFT' | 'MP4_HARD'
  keepOriginals: boolean
  selections?: OutputTrackSelection[]
  burnTrackId?: string | null
}
export interface OutputProfileCapability {
  mode: OutputProfile['mode']
  available: boolean
  reason: string
  trackSelectionAvailable: boolean
}

export interface SourceChallenge {
  domain: string
  url?: string
  source?: string
  code: string
  error: string
}
export interface SearchResponse {
  results: AnimeResult[]
  challenges: SourceChallenge[]
  errors: { source: string; message: string; url?: string; domain?: string }[]
}
export interface CatalogueSource {
  id: string
  name: string
  type: string
  runtime?: string
  lang: string
  baseUrl: string
  isEnabled: boolean
  views: { id: string; label: string }[]
  multiTags: boolean
  nsfw?: boolean
  iconUrl?: string
  version?: string
  pkg?: string
  configurable?: boolean
}
export interface CatalogueFilters {
  nativeFilters?: import('./extensions').NativeFilter[]
  tags: { id: string; label: string; group: string; param?: string; value?: string }[]
  groups?: { name: string; param?: string; single?: boolean }[]
  orders: { id: string; label: string; value?: string }[]
}
export interface CataloguePage {
  source: string
  results: AnimeResult[]
  nextCursor: string | null
  queryScope: string
}

export interface AnimeResult {
  title: string
  url: string
  imageUrl: string
  source: string
  type?: string | null
  status?: string | null
  rating?: number | null
  latestEpisode?: string | null
  episodeInfo?: string | null
  version?: string | null
  genres?: string[]
  synopsis?: string | null
}

export interface SubtitleTrack {
  kind?: string
  label: string
  srclang?: string
  src: string
  default?: boolean
  embedded?: boolean
  codec?: string
  forced?: boolean
  streamIndex?: number
}

export interface LocalAudioTrack {
  index: number
  streamIndex: number
  srclang?: string
  lang?: string
  label: string
  codec: string
  channels?: number
  default?: boolean
  src: string
}

export interface Episode {
  number: string | number
  title: string
  isStandalone?: boolean
  preserveTitle?: boolean
  downloadPageUrl?: string | null
  playerUrl?: string | null
  directDownloadUrl?: string | null
  subtitleUrl?: string | null
  subtitlesEnabled?: boolean
  version?: string | null
  synopsis?: string | null
  thumbnailUrl?: string | null
  releaseDate?: string | null
  duration?: number | null
  isDownloaded?: boolean
  isWatched?: boolean
  downloadTaskId?: number | string | null
  nativeMetadata?: Record<string, unknown>
}

export interface LocalMetadataCandidate {
  provider: string
  providerId: string
  malId?: number | null
  title: string
  romajiTitle?: string
  englishTitle?: string
  synopsis?: string
  coverUrl?: string
  bannerUrl?: string
  genres?: string[]
  year?: number | null
  score?: number | null
  status?: string
  matchScore?: number
}

export interface AnimeDetail {
  studio?: string | null
  nativeMetadata?: Record<string, unknown>
  title: string
  originalTitle?: string | null
  url: string
  imageUrl: string
  hasCustomCover?: boolean
  bannerUrl?: string | null
  source: string
  synopsis?: string | null
  genres: string[]
  type?: string | null
  status?: string | null
  rating?: number | null
  score?: number | null
  releaseDate?: string | null
  backdropUrl?: string | null
  metadataProvider?: string | null
  metadataStatus?: string | null
  episodes: Episode[]
  version?: string | null
  availableVersions?: string[]
  relatedAnime?: AnimeResult[]
  relatedSeasons?: AnimeResult[]
}

export interface AnimeDetailResponse {
  sourceName?: string
  success: boolean
  anime: AnimeDetail
  source: string
  isFavorite: boolean
  autoDownload: boolean
  downloadedEpisodes: (string | number)[]
  watchedEpisodes: (string | number)[]
  totalEpisodes: number
  downloadedCount: number
  watchedCount: number
  fromCache?: boolean
  cachedAt?: string | null
  metadataEnrichmentStatus?: 'ready' | 'pending' | 'disabled' | 'unmatched' | 'offline'
  metadataLocale?: string
  metadataAntiSpoiler?: boolean
}

export interface MetadataEpisodeItem {
  episodeNumber?: number
  seasonNumber?: number
  absoluteEpisodeNumber?: number | null
  title?: string
  synopsis?: string
  thumbnailUrl?: string
  releaseDate?: string
  duration?: number | null
  provider?: string
}

export interface UniversalMetadataEnrichResponse {
  success: boolean
  status: 'ready' | 'disabled' | 'unmatched' | 'offline'
  locale?: string
  provider?: string
  canonicalKey?: string
  antiSpoiler?: boolean
  series?: Record<string, unknown>
  episodes?: {
    relative?: Record<string, MetadataEpisodeItem>
    absolute?: Record<string, MetadataEpisodeItem>
  }
  detail?: AnimeDetailResponse | null
}

export interface MetadataEnrichmentSettings {
  success?: boolean
  enabled: boolean
  hasTmdbApiKey: boolean
  tmdbKeyPreview: string
  tmdbFromEnv: boolean
  preferredLanguage: string
  antiSpoiler: boolean
}

export interface DownloadTask {
  outputProfile?: OutputProfile
  outputWarnings?: string[]
  mediaProgressSeconds?: number | null
  mediaTracks?: { id: string; kind: string; lang: string; label: string; automatic: boolean }[]
  exportStatus?: 'NOT_REQUESTED' | 'PENDING' | 'EXPORTING' | 'EXPORTED' | 'EXPORT_FAILED'
  exportUris?: string[]
  exportDestination?: string | null
  exportError?: string | null
  exportAttempts?: number
  exportedAt?: string | null
  id: number | string
  animeName: string
  animeUrl?: string | null
  episodeNumber: number | string
  fileName: string
  version?: string
  phase?: string | null
  rawStatus?: string
  filePath?: string | null
  savePath?: string | null
  fileUrl?: string | null
  status: 'queued' | 'downloading' | 'paused' | 'completed' | 'error' | 'cancelled' | string
  progress: number
  bytesDownloaded?: number
  downloadedBytes?: number
  totalBytes?: number
  downloadedSize?: string
  totalSize?: string
  downloadSpeed?: number
  speed?: string
  speedBytes?: number
  eta?: number
  error?: string | null
  source?: string | null
  selectedQuality?: string | null
  selectedServer?: string | null
  createdAt?: string | null
  completedAt?: string | null
  verificationDomain?: string | null
  verificationUrl?: string | null
  verificationStatus?: 'VALID' | 'MISSING' | 'CORRUPTED' | 'EMPTY' | 'UNVERIFIED' | string
  verificationError?: string | null
  videoDuration?: number | null
  formattedDuration?: string | null
  maxSpeedLimit?: number | null
  scheduledStartTime?: string | null
  imageUrl?: string | null
}

export interface DownloadSettings {
  maxConcurrentDownloads: number
  globalSpeedLimit: number
  plexOrganization?: boolean
  selectedUserAgent?: string
  defaultServer?: string
}

export interface DownloadStats {
  activeCount: number
  queuedCount: number
  completedCount: number
  errorCount: number
  totalSpeed: number
}

export interface AutoDownloadOptions {
  autoDownloadVersion?: string
  autoDownloadSubtitles?: boolean
  autoDownloadServer?: string | null
  autoDownloadQuality?: string | null
}

export interface FavoriteItem extends AutoDownloadOptions {
  id?: number
  url: string
  title: string
  imageUrl: string
  hasCustomCover?: boolean
  source: string
  autoDownload: boolean
  autoDownloadError?: string | null
  lastEpisodeChecked?: string | null
  newEpisodesCount?: number
  createdAt?: string
}

export interface HistoryItem {
  id?: number | string
  animeUrl?: string
  animeName?: string
  animeTitle?: string
  animeImageUrl?: string
  thumbnailUrl?: string
  episodeTitle?: string
  source?: string
  version?: string
  downloadTaskId?: string | number | null
  episodeNumber?: string | number
  lastPosition?: number
  duration?: number
  updatedAt?: string
  createdAt?: string
  status?: string
  entryKind?: 'download' | 'watched'
}

export interface ExtensionCapabilitiesSummary {
  popular?: boolean
  latest?: boolean
  search?: boolean
  multi_tags?: boolean
  tags_count?: number
  orders_count?: number
  feeds_count?: number
  custom_feeds?: string[]
  multisrc_theme?: string
}

export interface ExtensionSource {
  catalog_state?: string
  runtime?: 'recipe' | 'android-apk' | 'seanime'
  native_state?: string
  health?: import('./api').ExtensionHealth[]
  recipe_revision?: number
  supportsLatest?: boolean
  recipe_json?: string | null
  id: number | string
  pkg: string
  name: string
  lang?: string
  version?: string
  installed_version?: string | null
  available_version?: string | null
  available_apk_url?: string | null
  available_base_url?: string | null
  has_update?: boolean | number
  is_installed?: boolean
  is_torrent?: boolean
  trusted?: boolean
  awaiting_approval?: boolean
  nsfw?: boolean | number
  repo_name?: string | null
  updated_at?: string | null
  capabilities_summary?: ExtensionCapabilitiesSummary | null
  enabled?: boolean
  is_enabled?: boolean
  iconUrl?: string | null
  icon_url?: string | null
  baseUrl?: string | null
  base_url?: string | null
  isInstalled?: boolean
}

export interface HomeSummaryResponse {
  success: boolean
  favorites: FavoriteItem[]
  recentHistory: HistoryItem[]
  enabledNativeSources?: ExtensionSource[]
  enabledExtensions: ExtensionSource[]
  cachedReleases?: Record<string, AnimeResult[]>
}

export interface HomeFeedResponse {
  challenges?: SourceChallenge[]
  errors?: { source: string; message: string; url?: string; domain?: string }[]
  success: boolean
  latestReleases?: Record<string, AnimeResult[]>
  extensionsReleases?: Record<string, { name: string; releases: AnimeResult[] }>
  favorites: FavoriteItem[]
  recentHistory: HistoryItem[]
  enabledNativeSources?: ExtensionSource[]
  enabledExtensions: ExtensionSource[]
}

export interface VideoStreamInfo {
  success?: boolean
  streamUrl?: string
  videoUrl?: string
  audioStreamUrl?: string | null
  isHls?: boolean
  serverType?: string
  availableServers?: string[]
  qualities?: Record<string, string>
  videoQualities?: Record<string, string>
  selectedQuality?: string
  title?: string
  subtitles?: SubtitleTrack[]
  audioTracks?: LocalAudioTrack[]
  chapters?: import('../utils/playerPreferences').MediaChapter[]
  container?: string | null
  isDownloaded?: boolean
  taskId?: string | number | null
  filePath?: string
  sourceType?: string
  error?: string
  referer?: string
  headers?: Record<string, string>
}

export interface MediaFileInfo {
  success?: boolean
  taskId?: string
  fileName: string
  location?: string
  sizeBytes?: number | null
  createdAt?: string | null
  modifiedAt?: string | null
  container?: string
  durationSeconds?: number | null
  width?: number | null
  height?: number | null
  resolution?: string
  fps?: number | null
  videoCodec?: string
  pixelFormat?: string
  audioCodec?: string
  audioChannels?: number | null
  audioTracksCount?: number
  subtitleTracksCount?: number
  overallBitrate?: number | null
}

export * from './extensions'
