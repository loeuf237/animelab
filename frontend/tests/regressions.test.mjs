import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import { test } from 'node:test'
import ts from 'typescript'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import { tempModuleUrl } from './_temp-module.mjs'

const frUi = JSON.parse(
  await readFile(new URL('../../animelab/locales/fr/ui.json', import.meta.url), 'utf8'),
)
const frCommon = JSON.parse(
  await readFile(new URL('../../animelab/locales/fr/common.json', import.meta.url), 'utf8'),
)
globalThis.__regressionT = (key, params) => {
  let msg = key.startsWith('ui.') ? (frUi[key.slice(3)] ?? key) : (frCommon[key] ?? key)
  if (params && typeof params === 'object') {
    for (const [k, v] of Object.entries(params)) {
      msg = msg.replaceAll(`{${k}}`, String(v ?? ''))
    }
  }
  return msg
}
const vueI18nStubUrl = tempModuleUrl(
  'export const useI18n=()=>({t:globalThis.__regressionT});',
  'vue-i18n-stub',
)
const pullRefreshStubUrl = tempModuleUrl(
  'export const usePullToRefresh=()=>{};',
  'pull-refresh-stub',
)
const clickOutsideStubUrl = tempModuleUrl(
  'export const useClickOutside=()=>{}; export const useEscapeKey=()=>{};',
  'click-outside-stub',
)
const platformStubUrl = tempModuleUrl(
  'export const platformRuntime={value:"desktop"}; export const platformOs={value:"linux"}; export const isTouchDevice={value:false}; export const isStandalonePwa={value:false}; export const isMacOs={value:false}; export const isAndroidEngineBooting=()=>false; export const waitForAndroidEngine=async()=>({ready:true}); export const triggerHaptic=()=>{}; export const setNativeKeepScreenOn=()=>{}; export const syncNativeChrome=()=>{}; export const syncNativeTitle=()=>{}; export const formatShortcut=(k)=>`Ctrl + ${k}`; export const hasNativeAndroidPlayer=()=>false; export const openNativeAndroidPlayer=()=>null; export const resumeNativeAndroidPlayer=()=>false; export const closeDesktopPipWindow=async()=>false; export const readAndroidStartupPref=()=>null; export const writeAndroidStartupPref=()=>{};',
  'platform-stub',
)
const desktopPipStubUrl = tempModuleUrl(
  'export const clearDesktopPipHandoff=()=>{}; export const readDesktopPipHandoff=()=>null;',
  'desktop-pip-stub',
)
const playerPrefsStubUrl = tempModuleUrl(
  'export const computeEffectiveResumeSeconds=(p,d)=>{if(!Number.isFinite(p)||p<=0)return 0; if(Number.isFinite(d)&&d>0&&d<180)return 0; if(p<=15)return 0; if(Number.isFinite(d)&&d>0&&d-p<=15)return 0; return p;}; export const readPlayerUxPreferences=()=>({skipIntroSeconds:85,autoPlayNext:true,subtitleScalePercent:100,subtitleFont:"vlc",subtitleBgOpacity:0,aspectMode:"contain",showRemainingTime:false}); export const writePlayerUxPreferences=()=>{};',
  'player-prefs-stub',
)

// Load the actual TypeScript modules with the same dependencies as the app.
async function moduleUrl(path, replacements = {}, transform = (s) => s) {
  const source = transform(await readFile(new URL(path, import.meta.url), 'utf8'))
  let code = ts.transpileModule(source, {
    compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 },
  }).outputText
  for (const [name, url] of Object.entries(replacements)) {
    code = code.replaceAll(`'${name}'`, JSON.stringify(url))
    code = code.replaceAll(`"${name}"`, JSON.stringify(url))
  }
  code = code
    .replaceAll("'vue-i18n'", JSON.stringify(vueI18nStubUrl))
    .replaceAll('"vue-i18n"', JSON.stringify(vueI18nStubUrl))
    .replaceAll("'@/utils/pullRefresh'", JSON.stringify(pullRefreshStubUrl))
    .replaceAll('"@/utils/pullRefresh"', JSON.stringify(pullRefreshStubUrl))
    .replaceAll("'@/utils/clickOutside'", JSON.stringify(clickOutsideStubUrl))
    .replaceAll('"@/utils/clickOutside"', JSON.stringify(clickOutsideStubUrl))
    .replaceAll("'@/utils/locale'", JSON.stringify(localeUrl))
    .replaceAll("'@/stores/sourcePreferences'", JSON.stringify(sourcePreferencesUrl))
    .replaceAll("'@/utils/media'", JSON.stringify(mediaUtilsUrl))
    .replaceAll('"@/utils/media"', JSON.stringify(mediaUtilsUrl))
    .replaceAll("'@/utils/platform'", JSON.stringify(platformStubUrl))
    .replaceAll('"@/utils/platform"', JSON.stringify(platformStubUrl))
    .replaceAll("'@/utils/playerPreferences'", JSON.stringify(playerPrefsStubUrl))
    .replaceAll('"@/utils/playerPreferences"', JSON.stringify(playerPrefsStubUrl))
    .replaceAll("'@/utils/desktopPip'", JSON.stringify(desktopPipStubUrl))
    .replaceAll('"@/utils/desktopPip"', JSON.stringify(desktopPipStubUrl))
  return tempModuleUrl(code, path.split('/').pop() || 'module')
}

const localeSource = await readFile(new URL('../src/utils/locale.ts', import.meta.url), 'utf8')
const english = JSON.parse(
  await readFile(new URL('../src/locales/en.json', import.meta.url), 'utf8'),
)
const manifestData = JSON.parse(
  await readFile(new URL('../../animelab/locales/manifest.json', import.meta.url), 'utf8'),
)
const manifestStubUrl = tempModuleUrl(
  `export default ${JSON.stringify(manifestData)};`,
  'manifest-stub',
)
const localeCode = ts
  .transpileModule(localeSource, {
    compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 },
  })
  .outputText.replace("'vue'", JSON.stringify(import.meta.resolve('vue')))
  .replace("'@locales/manifest.json'", JSON.stringify(manifestStubUrl))
  .replace("import english from '@/locales/en.json';", `const english=${JSON.stringify(english)};`)
const localeUrl = tempModuleUrl(localeCode, 'locale')
// The preference module needs only the already initialized locale.
let sourcePreferencesUrl = ''
let mediaUtilsUrl = ''
sourcePreferencesUrl = await moduleUrl('../src/stores/sourcePreferences.ts', {
  vue: import.meta.resolve('vue'),
  pinia: import.meta.resolve('pinia'),
})
mediaUtilsUrl = await moduleUrl('../src/utils/media.ts')

const notificationsUrl = await moduleUrl('../src/stores/notifications.ts', {
  vue: import.meta.resolve('vue'),
  pinia: import.meta.resolve('pinia'),
})
const { useNotifications } = await import(notificationsUrl)
const apiUrl = await moduleUrl('../src/api/client.ts')
const { api } = await import(apiUrl)
const { useLibraryStore } = await import(
  await moduleUrl('../src/stores/library.ts', {
    '@/api/client': apiUrl,
    '@/stores/notifications': notificationsUrl,
    vue: import.meta.resolve('vue'),
    pinia: import.meta.resolve('pinia'),
  })
)
const { getRouterBase } = await import(await moduleUrl('../src/router/base.ts'))

test('navigation keeps the SPA prefix on entry and deep links', async () => {
  for (const [pathname, expected] of [
    ['/spa', '/spa/'],
    ['/spa/anime', '/spa/'],
    ['/app', '/app/'],
    ['/app/library', '/app/'],
    ['/', '/'],
    ['/spa-other', '/'],
  ]) {
    const base = getRouterBase(pathname)
    assert.equal(base, expected)
    const router = createRouter({
      history: createMemoryHistory(base),
      routes: [{ path: '/downloads', component: {} }],
    })
    await router.push('/downloads')
    assert.equal(router.resolve('/downloads').href, `${base}downloads`)
  }
})

test('unwatch sends false and keeps separate VF/VOSTFR state', async () => {
  const previousFetch = globalThis.fetch
  const bodies = []
  globalThis.fetch = async (url, config) => {
    bodies.push(JSON.parse(config.body))
    return new Response(JSON.stringify({ success: true }))
  }
  try {
    await api.markEpisodeWatched({ animeUrl: 'anime', episodeNumber: 1, watched: false })
    assert.equal(bodies[0].watched, false)
    setActivePinia(createPinia())
    const library = useLibraryStore()
    assert.equal(library.isWatched('anime', 1, 'VF'), undefined)
    await library.markWatched('anime', 1, true, 'VF')
    await library.markWatched('anime', 1, true, 'VOSTFR')
    await library.markWatched('anime', 1, false, 'VF')
    assert.equal(library.isWatched('anime', 1, 'VF'), false)
    assert.equal(library.isWatched('anime', 1, 'VOSTFR'), true)
    assert.equal(bodies.at(-1).version, 'VF')
    assert.equal(bodies.at(-1).watched, false)
  } finally {
    globalThis.fetch = previousFetch
  }
})

const episodeUtilsUrl = await moduleUrl('../src/utils/episodes.ts')
const { buildEpisodeRowKeys, episodeKey, episodeFileName } = await import(episodeUtilsUrl)
const { usePlayerStore } = await import(
  await moduleUrl('../src/stores/player.ts', {
    './verification': tempModuleUrl(
      'export const useVerificationStore=()=>({clearPending(){},waitForVerification(){}}); export const challengeFromError=()=>null;',
      'verification-stub',
    ),
    '@/api/client': apiUrl,
    '@/utils/episodes': episodeUtilsUrl,
    vue: import.meta.resolve('vue'),
    pinia: import.meta.resolve('pinia'),
  })
)

test('VF selection and subtitle overrides do not include the VOSTFR counterpart', () => {
  const vf = { number: 1, version: 'VF', playerUrl: 'https://anime/vf/1' }
  const vo = { number: 1, version: 'VOSTFR', playerUrl: 'https://anime/vo/1' }
  const selected = new Set([episodeKey(vf)])
  assert.deepEqual(
    [vf, vo].filter((ep) => selected.has(episodeKey(ep))),
    [vf],
  )
  assert.notEqual(episodeFileName('Anime', vf), episodeFileName('Anime', vo))
  assert.notEqual(episodeKey(vf), episodeKey({ ...vf, playerUrl: 'https://other/vf/1' }))
})

test('player next and previous stay in the selected language', async () => {
  setActivePinia(createPinia())
  const player = usePlayerStore()
  const previous = api.resolveVideoStream
  api.resolveVideoStream = async () => ({ streamUrl: 'https://cdn/video.mp4' })
  try {
    const episodes = [
      { number: 1, version: 'VF', playerUrl: 'https://vf/1' },
      { number: 1, version: 'VOSTFR', playerUrl: 'https://vo/1' },
      { number: 2, version: 'VF', playerUrl: 'https://vf/2' },
      { number: 2, version: 'VOSTFR', playerUrl: 'https://vo/2' },
    ]
    await player.openPlayer('Anime', 'anime', 'french-manga', episodes[0], episodes)
    await player.playNext()
    assert.equal(player.currentEpisode.version, 'VF')
    assert.equal(player.currentEpisode.number, 2)
    assert.equal(player.hasNext, false)
    await player.playPrev()
    assert.equal(player.currentEpisode.playerUrl, 'https://vf/1')
    assert.equal(player.hasPrev, false)
  } finally {
    api.resolveVideoStream = previous
  }
})

test('single download sends the selected language and parent anime URL', async () => {
  const previousFetch = globalThis.fetch
  let body
  globalThis.fetch = async (url, config) => {
    body = JSON.parse(config.body)
    return new Response(JSON.stringify({ success: true }))
  }
  try {
    await api.startEpisodeDownload({
      animeName: 'Anime',
      animeUrl: 'anime',
      episodeNumber: 1,
      version: 'VF',
      url: 'https://vf/1',
    })
    assert.equal(body.version, 'VF')
    assert.equal(body.animeUrl, 'anime')
  } finally {
    globalThis.fetch = previousFetch
  }
})

test('the actual detail view queues only the checked VF episode', async () => {
  const detail = {
    anime: {
      title: 'Anime',
      url: 'https://anime/title',
      episodes: [
        { number: 1, version: 'VF', playerUrl: 'https://anime/vf/1' },
        { number: 1, version: 'VOSTFR', playerUrl: 'https://anime/vo/1' },
      ],
    },
    source: 'french-manga',
    watchedEpisodes: [],
  }
  const captured = []
  globalThis.__episodeTest = { detail, captured }
  const inline = (source, label = 'inline') => tempModuleUrl(source, label)
  const code = await moduleUrl(
    '../src/views/AnimeDetailView.vue',
    {
      '@/api/client': inline(
        'export const api={deleteDownloadedEpisode:async()=>({success:true,deletedFiles:0,removedTaskIds:[]})};',
      ),
      '@/utils/episodes': episodeUtilsUrl,
      '@/stores/notifications': inline('export const useNotifications=()=>({notify:()=>{}});'),
      '@/stores/verification': inline('export const useVerificationStore=()=>({refresh:()=>{}});'),
      '@/stores/searchContext': inline('export const useSearchContext=()=>({restore:()=>{}});'),
      vue: inline(
        `export {ref,computed} from '${import.meta.resolve('vue')}'; export const onMounted=()=>{}; export const onUnmounted=()=>{}; export const watch=()=>{};`,
      ),
      'vue-router': inline(
        `export const useRouter=()=>({push:()=>{}}); export const useRoute=()=>({query:{}});`,
      ),
      '@/stores/anime': inline(
        `export const useAnimeStore=()=>({currentDetail:globalThis.__episodeTest.detail});`,
      ),
      '@/stores/player': inline(`export const usePlayerStore=()=>({});`),
      '@/stores/library': inline(
        `export const useLibraryStore=()=>({favorites:[],isWatched:()=>undefined});`,
      ),
      '@/stores/downloads': inline(
        `export const useDownloadStore=()=>({startBatchDownload:async p=>{globalThis.__episodeTest.captured.push(p);return {success:true};}});`,
      ),
    },
    (s) =>
      s
        .split('<script setup lang="ts">')[1]
        .split('</script>')[0]
        .replace("import ConfirmDialog from '@/components/ConfirmDialog.vue';", '')
        .replace(
          "const emit = defineEmits<{(event: 'open-palette'): void}>();",
          'const emit=()=>{};',
        ) +
      '\nexport {toggleEpisodeSelection, downloadSelectedEpisodes, confirmBatchDownload, triggerBatchPreset, toggleEpSub, epSubtitles, pendingBatch, batchQuality};',
  )
  const view = await import(code)
  view.toggleEpisodeSelection(episodeKey(detail.anime.episodes[0]))
  view.toggleEpSub(detail.anime.episodes[0])
  view.downloadSelectedEpisodes()
  assert.equal(captured.length, 0, 'preview must never start a download')
  assert.equal(view.pendingBatch.value.episodes[0].version, 'VF')
  view.batchQuality.value = '480p'
  view.toggleEpSub(detail.anime.episodes[0])
  await view.confirmBatchDownload()
  assert.equal(captured.length, 1)
  assert.equal(captured[0].episodes.length, 1)
  assert.equal(
    captured[0].preferredQuality,
    undefined,
    'the confirmed request must use the previewed quality',
  )
  assert.equal(captured[0].episodes[0].version, 'VF')
  assert.equal(captured[0].episodes[0].url, 'https://anime/vf/1')
  assert.equal(captured[0].episodes[0].downloadSubtitles, true)
  assert.equal(view.epSubtitles.value[episodeKey(detail.anime.episodes[1])], undefined)
  delete globalThis.__episodeTest
})

test('duplicate episode rows receive distinct row keys and toggling one selects only that row', async () => {
  const dupA = {
    number: 1,
    title: 'Episode 1',
    version: 'VOSTFR',
    playerUrl: 'https://on.jetanimes.com/episodes/dup-1/',
  }
  const dupB = {
    number: 1,
    title: 'Episode 1',
    version: 'VOSTFR',
    playerUrl: 'https://on.jetanimes.com/episodes/dup-1/',
  }
  const season2 = {
    number: 1,
    title: 'S02E01 — Episode 1',
    version: 'VOSTFR',
    playerUrl: 'https://on.jetanimes.com/episodes/s2-1/',
    nativeMetadata: { season: 2 },
  }
  const rowMap = buildEpisodeRowKeys([dupA, dupB, season2])
  assert.notEqual(rowMap.get(dupA), rowMap.get(dupB))
  assert.equal(
    episodeFileName('The Ramparts of Ice', season2),
    'The Ramparts of Ice - S02E01 [VOSTFR].mp4',
  )

  const detail = {
    anime: {
      title: 'The Ramparts of Ice',
      url: 'https://on.jetanimes.com/serie/the-ramparts-of-ice/',
      episodes: [dupA, dupB, season2],
    },
    source: 'eu.kanade.tachiyomi.animeextension.fr.jetanime',
    watchedEpisodes: [],
  }
  const captured = []
  globalThis.__episodeTest = { detail, captured }
  const inline = (source, label = 'inline') => tempModuleUrl(source, label)
  const code = await moduleUrl(
    '../src/views/AnimeDetailView.vue',
    {
      '@/api/client': inline(
        'export const api={deleteDownloadedEpisode:async()=>({success:true,deletedFiles:0,removedTaskIds:[]})};',
      ),
      '@/utils/episodes': episodeUtilsUrl,
      '@/stores/notifications': inline('export const useNotifications=()=>({notify:()=>{}});'),
      '@/stores/verification': inline('export const useVerificationStore=()=>({refresh:()=>{}});'),
      '@/stores/searchContext': inline('export const useSearchContext=()=>({restore:()=>{}});'),
      vue: inline(
        `export {ref,computed} from '${import.meta.resolve('vue')}'; export const onMounted=()=>{}; export const onUnmounted=()=>{}; export const watch=()=>{};`,
      ),
      'vue-router': inline(
        `export const useRouter=()=>({push:()=>{}}); export const useRoute=()=>({query:{}});`,
      ),
      '@/stores/anime': inline(
        `export const useAnimeStore=()=>({currentDetail:globalThis.__episodeTest.detail});`,
      ),
      '@/stores/player': inline(`export const usePlayerStore=()=>({});`),
      '@/stores/library': inline(
        `export const useLibraryStore=()=>({favorites:[],isWatched:()=>undefined});`,
      ),
      '@/stores/downloads': inline(
        `export const useDownloadStore=()=>({startBatchDownload:async p=>{globalThis.__episodeTest.captured.push(p);return {success:true};}});`,
      ),
    },
    (s) =>
      s
        .split('<script setup lang="ts">')[1]
        .split('</script>')[0]
        .replace("import ConfirmDialog from '@/components/ConfirmDialog.vue';", '')
        .replace(
          "const emit = defineEmits<{(event: 'open-palette'): void}>();",
          'const emit=()=>{};',
        ) +
      '\nexport {rowKey, selectedEpisodes, toggleEpisodeSelection, downloadSelectedEpisodes, pendingBatch};',
  )
  const view = await import(code)
  view.toggleEpisodeSelection(view.rowKey(dupA))
  assert.equal(view.selectedEpisodes.value.has(view.rowKey(dupA)), true)
  assert.equal(view.selectedEpisodes.value.has(view.rowKey(dupB)), false)
  assert.equal(view.selectedEpisodes.value.size, 1)
  view.downloadSelectedEpisodes()
  assert.equal(view.pendingBatch.value.episodes.length, 1)
  delete globalThis.__episodeTest
})

test('favorite removal can be undone without losing automatic download preferences', async (t) => {
  setActivePinia(createPinia())
  const original = { ...api }
  const saved = {
    url: 'anime',
    title: 'Anime',
    imageUrl: 'cover',
    source: 'french-manga',
    autoDownload: true,
  }
  let records = [{ ...saved }],
    additions = 0
  api.getFavorites = async () => records.map((item) => ({ ...item }))
  api.removeFavorite = async () => {
    records = []
    return { success: true }
  }
  api.addFavorite = async (item) => {
    additions++
    records.push({ ...item })
    return { success: true }
  }
  const notifications = useNotifications()
  t.after(() => {
    Object.assign(api, original)
    for (const item of [...notifications.items]) notifications.dismiss(item.id)
  })
  const library = useLibraryStore()
  await library.fetchFavorites()
  await library.toggleFavorite(saved)
  assert.equal(library.favorites.length, 0)
  const undo = notifications.items[0]
  assert.equal(undo.action.label, 'Annuler')
  await undo.action.run()
  await undo.action.run()
  assert.equal(additions, 1, 'restoring twice must not create a duplicate')
  assert.equal(library.favorites[0].autoDownload, true)
})

const downloadsUrl = await moduleUrl('../src/stores/downloads.ts', {
  '@/api/client': apiUrl,
  vue: import.meta.resolve('vue'),
  pinia: import.meta.resolve('pinia'),
})
const { useDownloadStore } = await import(downloadsUrl)

test('download display distinguishes finalization and unknown sizes without inventing progress', async (t) => {
  setActivePinia(createPinia())
  const original = { ...api }
  t.after(() => Object.assign(api, original))
  api.getDownloadTasks = async () => [
    { id: 1, status: 'MUXING', downloadedBytes: 123, totalBytes: 0, progress: 100 },
    {
      id: 2,
      status: 'DOWNLOADING',
      phase: 'subtitles',
      downloadedBytes: 321,
      totalBytes: 0,
      progress: 0,
    },
  ]
  const store = useDownloadStore()
  await store.fetchTasks()
  assert.equal(store.tasks[0].phase, 'muxing')
  assert.equal(store.tasks[0].rawStatus, 'MUXING')
  assert.equal(store.stats.activeCount, 2)
  const inline = (source, label = 'inline') => tempModuleUrl(source, label)
  const verificationCalls = []
  const verificationStoreUrl = inline(
    `export const useVerificationStore=()=>({
      job: null,
      busy: false,
      error: '',
      preferredMode: (domain) => (domain === 'hanime.tv' ? 'webview' : null),
      modes: () => [{ id: 'webview', available: true, capturesCookies: true }],
      refresh: async () => {},
      start: async (domain, mode) => { globalThis.__verifCalls.push([domain, mode]); },
      complete: async () => {},
      cancel: async () => {},
      waitForVerification: () => {},
      clearPending: () => {},
    });`,
  )
  globalThis.__verifCalls = verificationCalls
  const view = await import(
    await moduleUrl(
      '../src/views/DownloadsView.vue',
      {
        '@/api/client': apiUrl,
        '@/stores/downloads': downloadsUrl,
        '@/stores/notifications': notificationsUrl,
        '@/stores/verification': verificationStoreUrl,
        '@/stores/library': inline('export const useLibraryStore=()=>({favorites:[]});'),
        '@/stores/player': inline('export const usePlayerStore=()=>({});'),
        '@/utils/swipeDismiss': inline(
          'export const useSwipeDismiss=()=>({swipeStyle:{value:undefined},onTouchStart:()=>{},onTouchMove:()=>{},onTouchEnd:()=>{},onTouchCancel:()=>{}});',
        ),
        'vue-router': inline('export const useRouter=()=>({push:()=>{}});'),
        vue: inline(
          `export {ref,computed} from '${import.meta.resolve('vue')}'; export const watch=()=>{}; export const onMounted=()=>{}; export const onActivated=()=>{}; export const onUnmounted=()=>{};`,
        ),
      },
      (s) =>
        s
          .split('<script setup lang="ts">')[1]
          .split('</script>')[0]
          .replace(/defineOptions\(\{\s*name:\s*'DownloadsView'\s*\}\);?/, '') +
        '\nexport {getStatusLabel,progressText,getVisualProgress,filteredTasks,tab,errorTasksCount,verificationPrimaryLabel,startTaskVerification};',
    )
  )
  assert.equal(view.verificationPrimaryLabel('hanime.tv'), 'Vérifier dans la WebView')
  await view.startTaskVerification({ id: '99', verificationDomain: 'hanime.tv' })
  assert.deepEqual(verificationCalls, [['hanime.tv', 'webview']])
  delete globalThis.__verifCalls
  assert.equal(view.getStatusLabel(store.tasks[0]), 'Fusion des sous-titres')
  assert.equal(view.getStatusLabel(store.tasks[1]), 'Sous-titres')
  assert.match(view.progressText(store.tasks[0]), /taille totale inconnue/)
  assert.doesNotMatch(view.progressText(store.tasks[0]), /0 %|100 %/)
  assert.equal(view.getVisualProgress({ status: 'failed', progress: 0 }), 0)
  assert.equal(view.getVisualProgress({ status: 'downloading', progress: 100 }), 99)
  assert.equal(view.getVisualProgress({ status: 'completed', progress: 100 }), 100)
  store.tasks = [
    { id: 3, status: 'completed', progress: 100, exportStatus: 'EXPORT_FAILED' },
    { id: 4, status: 'completed', progress: 100, exportStatus: 'EXPORTED' },
  ]
  assert.equal(store.stats.completedCount, 2)
  assert.equal(store.stats.errorCount, 1)
  assert.equal(view.getStatusLabel(store.tasks[0]), 'Vidéo vérifiée')
  assert.deepEqual(
    view.filteredTasks.value.map((t) => t.id),
    [3],
    'failed exports remain visible in the default queue',
  )
  view.tab.value = 'errors'
  assert.deepEqual(
    view.filteredTasks.value.map((t) => t.id),
    [3],
  )
  assert.equal(view.errorTasksCount.value, 1)
})

const searchContextUrl = await moduleUrl('../src/stores/searchContext.ts', {
  vue: import.meta.resolve('vue'),
  pinia: import.meta.resolve('pinia'),
})
const { useSearchContext } = await import(searchContextUrl)
test('only the detail opened from search can request restoration of its results', () => {
  setActivePinia(createPinia())
  const context = useSearchContext()
  context.markDetail('naruto')
  assert.equal(context.restore('other'), false)
  assert.equal(context.restoreSequence, 0)
  assert.equal(context.restore('naruto'), true)
  assert.equal(context.restoreSequence, 1)
})

test('tracking options reach the API and server-confirmed preferences survive toggling', async (t) => {
  setActivePinia(createPinia())
  const original = { ...api }
  const saved = {
    url: 'anime',
    title: 'Anime',
    source: 'animepahe',
    imageUrl: '',
    autoDownload: true,
    autoDownloadVersion: 'VF',
    autoDownloadSubtitles: true,
  }
  const calls = []
  api.getFavorites = async () => [{ ...saved }]
  api.toggleAutoDownload = async (url, enabled, options) => {
    calls.push({ url, enabled, options })
    Object.assign(saved, options, { autoDownload: enabled })
    return { success: true, favorite: { ...saved } }
  }
  const notifications = useNotifications()
  t.after(() => {
    Object.assign(api, original)
    for (const item of [...notifications.items]) notifications.dismiss(item.id)
  })
  const store = useLibraryStore()
  await store.fetchFavorites()
  await store.saveAutoDownload(store.favorites[0], {
    autoDownloadVersion: 'VOSTFR',
    autoDownloadQuality: '720p',
    autoDownloadSubtitles: true,
  })
  assert.equal(calls[0].options.autoDownloadVersion, 'VOSTFR')
  await store.toggleAutoDownload(saved.url, true)
  assert.equal(store.favorites[0].autoDownload, false)
  assert.equal(store.favorites[0].autoDownloadVersion, 'VOSTFR')
  assert.equal(store.favorites[0].autoDownloadQuality, '720p')
})

test('verified media and failed exports retain independent display states', async (t) => {
  const locale = await import(localeUrl)
  const previousLanguage = locale.language.value
  locale.applyLanguage('fr')
  t.after(() => locale.applyLanguage(previousLanguage))
  setActivePinia(createPinia())
  const original = { ...api }
  t.after(() => Object.assign(api, original))
  api.getDownloadTasks = async () => [
    {
      id: 7,
      status: 'COMPLETED',
      progress: 100,
      exportStatus: 'EXPORT_FAILED',
      exportError: 'Folder revoked',
      exportAttempts: 2,
      exportUris: [],
    },
  ]
  const store = useDownloadStore()
  await store.fetchTasks()
  assert.equal(store.tasks[0].status, 'completed')
  assert.equal(store.tasks[0].exportStatus, 'EXPORT_FAILED')
  assert.equal(store.tasks[0].exportAttempts, 2)
  const { parse, compileScript } = await import('@vue/compiler-sfc')
  const component = await import(
    await moduleUrl(
      '../src/components/ExportStatusNotice.vue',
      { vue: import.meta.resolve('vue') },
      (source) => {
        const { descriptor } = parse(source)
        return compileScript(descriptor, { id: 'export-status-test', inlineTemplate: true }).content
      },
    )
  )
  const { createSSRApp } = await import('vue')
  const { renderToString } = await import('vue/server-renderer')
  const renderNotice = (props) => {
    const app = createSSRApp(component.default, props)
    app.config.globalProperties.$t = globalThis.__regressionT
    return renderToString(app)
  }
  const failed = await renderNotice({ task: store.tasks[0], native: true })
  assert.match(failed, /Export à reprendre/)
  assert.match(failed, /vidéo vérifiée reste disponible/)
  assert.doesNotMatch(failed, /Exporté vers le stockage/)
  const unknown = await renderNotice({
    task: { status: 'completed', exportStatus: 'NOT_REQUESTED' },
    native: true,
  })
  assert.match(unknown, /Export non renseigné/)
  const done = await renderNotice({
    task: {
      status: 'completed',
      exportStatus: 'EXPORTED',
      exportDestination: 'Downloads/AnimeLab',
    },
    native: true,
  })
  assert.match(done, /Exporté vers le stockage/)
  assert.match(done, /Downloads\/AnimeLab/)
})

test('already downloaded episodes are excluded from selection and re-download presets', async () => {
  const downloadedEp = {
    number: 1,
    title: 'Épisode 1',
    version: 'VF',
    downloadPageUrl: 'https://anime/vf/1',
    playerUrl: 'https://anime/vf/watch-1',
    isDownloaded: true,
    isWatched: false,
    downloadTaskId: 'local-abc123',
  }
  const availableEp = {
    number: 2,
    title: 'Épisode 2',
    version: 'VF',
    downloadPageUrl: 'https://anime/vf/2',
    playerUrl: 'https://anime/vf/watch-2',
    isDownloaded: false,
    isWatched: false,
  }
  const detail = {
    anime: {
      title: 'One Punch Man (VF)',
      url: 'https://anime/vf',
      episodes: [downloadedEp, availableEp],
    },
    source: 'voir-anime',
    watchedEpisodes: [],
  }
  const captured = []
  const singleDownloads = []
  globalThis.__episodeTest = { detail, captured, singleDownloads }
  const inline = (source, label = 'inline') => tempModuleUrl(source, label)
  const code = await moduleUrl(
    '../src/views/AnimeDetailView.vue',
    {
      '@/api/client': inline(
        'export const api={deleteDownloadedEpisode:async()=>({success:true,deletedFiles:0,removedTaskIds:[]})};',
      ),
      '@/utils/episodes': episodeUtilsUrl,
      '@/stores/notifications': inline('export const useNotifications=()=>({notify:()=>{}});'),
      '@/stores/verification': inline('export const useVerificationStore=()=>({refresh:()=>{}});'),
      '@/stores/searchContext': inline('export const useSearchContext=()=>({restore:()=>{}});'),
      vue: inline(
        `export {ref,computed} from '${import.meta.resolve('vue')}'; export const onMounted=()=>{}; export const onUnmounted=()=>{}; export const watch=()=>{};`,
      ),
      'vue-router': inline(
        `export const useRouter=()=>({push:()=>{}}); export const useRoute=()=>({query:{}});`,
      ),
      '@/stores/anime': inline(
        `export const useAnimeStore=()=>({currentDetail:globalThis.__episodeTest.detail});`,
      ),
      '@/stores/player': inline(`export const usePlayerStore=()=>({});`),
      '@/stores/library': inline(
        `export const useLibraryStore=()=>({favorites:[],isWatched:()=>undefined});`,
      ),
      '@/stores/downloads': inline(
        `export const useDownloadStore=()=>({tasks:[],startDownload:async p=>{globalThis.__episodeTest.singleDownloads.push(p);return {success:true};},startBatchDownload:async p=>{globalThis.__episodeTest.captured.push(p);return {success:true};}});`,
      ),
    },
    (s) =>
      s
        .split('<script setup lang="ts">')[1]
        .split('</script>')[0]
        .replace("import ConfirmDialog from '@/components/ConfirmDialog.vue';", '')
        .replace(
          "const emit = defineEmits<{(event: 'open-palette'): void}>();",
          'const emit=()=>{};',
        ) +
      '\nexport {rowKey, isEpisodeDownloaded, selectedEpisodes, toggleEpisodeSelection, selectAllEpisodes, selectUnwatchedEpisodes, invertSelection, triggerBatchPreset, downloadSelectedEpisodes, downloadEp, pendingBatch};',
  )
  const view = await import(code)
  assert.equal(view.isEpisodeDownloaded(downloadedEp), true)
  assert.equal(view.isEpisodeDownloaded(availableEp), false)

  view.toggleEpisodeSelection(view.rowKey(downloadedEp))
  assert.equal(view.selectedEpisodes.value.size, 0)

  view.selectAllEpisodes()
  assert.deepEqual([...view.selectedEpisodes.value], [view.rowKey(availableEp)])

  view.selectUnwatchedEpisodes()
  assert.deepEqual([...view.selectedEpisodes.value], [view.rowKey(availableEp)])

  view.invertSelection()
  assert.equal(view.selectedEpisodes.value.has(view.rowKey(downloadedEp)), false)
  assert.equal(view.selectedEpisodes.value.has(view.rowKey(availableEp)), false)

  view.invertSelection()
  assert.deepEqual([...view.selectedEpisodes.value], [view.rowKey(availableEp)])

  await view.downloadEp(downloadedEp)
  assert.equal(singleDownloads.length, 0)

  view.triggerBatchPreset('all')
  assert.equal(view.pendingBatch.value.episodes.length, 1)
  assert.equal(view.pendingBatch.value.episodes[0].number, 2)
  delete globalThis.__episodeTest
})

test('verification store honors server preferredMode hint before falling back to webview', async () => {
  setActivePinia(createPinia())
  const browserUrl = await moduleUrl('../src/utils/browser.ts')
  const { useVerificationStore } = await import(
    await moduleUrl('../src/stores/verification.ts', {
      '@/api/client': apiUrl,
      '@/utils/browser': browserUrl,
      '@/utils/platform': tempModuleUrl(
        'export const platformRuntime = { value: "desktop" };',
        'platform-stub',
      ),
      vue: import.meta.resolve('vue'),
      pinia: import.meta.resolve('pinia'),
    })
  )
  const original = api.getNetworkSessions
  let payload = {
    browsers: [{ name: 'microsoft-edge' }],
    webviewAvailable: true,
    platform: 'desktop',
    clientLocal: true,
    preferredMode: 'browser',
    modes: [
      { id: 'manual', available: true, capturesCookies: false, reason: null },
      { id: 'browser', available: true, capturesCookies: true, reason: null },
      { id: 'webview', available: true, capturesCookies: true, reason: null },
    ],
    sessions: [
      {
        domain: 'hanime.tv',
        verificationRequired: true,
        usesProxy: false,
        preferredMode: 'browser',
        modes: [
          { id: 'browser', available: true, capturesCookies: true, reason: null },
          { id: 'webview', available: true, capturesCookies: true, reason: null },
        ],
      },
    ],
  }
  api.getNetworkSessions = async () => payload
  const origNav = globalThis.navigator
  if (!origNav) globalThis.navigator = { userAgent: '' }
  try {
    const store = useVerificationStore()
    await store.refresh()
    assert.equal(store.preferredMode('hanime.tv'), 'browser')

    payload = {
      ...payload,
      preferredMode: 'webview',
      sessions: [{ ...payload.sessions[0], preferredMode: 'webview' }],
    }
    await store.refresh()
    assert.equal(store.preferredMode('hanime.tv'), 'webview')

    payload = {
      ...payload,
      preferredMode: null,
      sessions: [{ ...payload.sessions[0], preferredMode: null }],
    }
    await store.refresh()
    assert.equal(store.preferredMode('hanime.tv'), 'webview')
  } finally {
    api.getNetworkSessions = original
    if (!origNav) delete globalThis.navigator
  }
})

test('HomeView exposes a discreet verification button directly without forcing a search', async () => {
  const src = await readFile(new URL('../src/views/HomeView.vue', import.meta.url), 'utf8')
  assert.match(src, /class="source-feed-verify"/)
  assert.match(src, /\$t\(['"]ui\.verify_access['"]\)/)
  assert.equal(frUi.verify_access, 'Vérifier l’accès')
  assert.match(src, /startHomeVerification\(challenge\.domain\)/)
  assert.doesNotMatch(src, /Lancez une recherche pour voir les options d’accès/)
})

test('DownloadsView avoids stuck indeterminate progress bar when visual progress > 0', async () => {
  const src = await readFile(new URL('../src/views/DownloadsView.vue', import.meta.url), 'utf8')
  assert.match(src, /getVisualProgress\(task\)\s*<=\s*0/)
})
