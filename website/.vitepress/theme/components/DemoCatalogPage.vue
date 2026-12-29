<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useData } from 'vitepress'
import {
  Bookmark,
  BookmarkCheck,
  Check,
  ChevronDown,
  Clock,
  Compass,
  Copy,
  Download,
  ExternalLink,
  Film,
  Gauge,
  HardDrive,
  History,
  Library,
  Palette,
  PanelLeftClose,
  PanelLeftOpen,
  Pause,
  Play,
  Puzzle,
  Search,
  ShieldCheck,
  SlidersHorizontal,
  Subtitles,
  Trash2,
  X,
} from 'lucide-vue-next'

const { lang, isDark } = useData()
const isFr = computed(() => lang.value.startsWith('fr'))

const MANIFEST_URL = 'https://getanimelab.pages.dev/demo/open-animation.json'
const MARKETPLACE_URL = 'https://getanimelab.pages.dev/demo/marketplace.json'

type NavTab = 'sources' | 'library' | 'downloads' | 'history' | 'extensions' | 'appearance'
type PaletteId = 'sarcelle' | 'classic' | 'indigo' | 'lavender' | 'ember' | 'anikku' | 'amoled'
type FilterId = 'all' | 'subtitles' | 'mkv'

interface DemoSource {
  label: string
  url: string
  browserPlayable: boolean
  sizeLabel: string
}

interface DemoSubtitle {
  srclang: string
  label: string
  src: string
}

interface DemoFilm {
  id: string
  title: string
  studio: string
  license: string
  duration: string
  year: string
  accent: string
  gradient: string
  formats: string
  subtitlesSummary: string
  hasMkv: boolean
  desc: string
  projectUrl: string
  sources: DemoSource[]
  subtitles: DemoSubtitle[]
}

interface VttCue {
  start: number
  end: number
  text: string
}

interface DownloadTask {
  id: string
  filmId: string
  filmTitle: string
  formatLabel: string
  sizeLabel: string
  progress: number
  status: 'downloading' | 'muxing' | 'paused' | 'completed'
  speedMbps: number
}

interface HistoryEntry {
  filmId: string
  filmTitle: string
  sourceLabel: string
  positionSec: number
  durationSec: number
  playedAt: string
}

interface PaletteSpec {
  id: PaletteId
  labelEn: string
  labelFr: string
  dark: {
    bg: string
    sidebar: string
    panel: string
    panelStrong: string
    surface: string
    text: string
    muted: string
    faint: string
    accent: string
    accent2: string
    accentSoft: string
    onAccent: string
    line: string
  }
  light: {
    bg: string
    sidebar: string
    panel: string
    panelStrong: string
    surface: string
    text: string
    muted: string
    faint: string
    accent: string
    accent2: string
    accentSoft: string
    onAccent: string
    line: string
  }
}

const PALETTES: PaletteSpec[] = [
  {
    id: 'sarcelle',
    labelEn: 'Teal',
    labelFr: 'Sarcelle',
    dark: {
      bg: '#0c1314',
      sidebar: '#10191b',
      panel: '#141f21',
      panelStrong: '#1a282b',
      surface: '#213236',
      text: '#e8f1f2',
      muted: '#9fb4b8',
      faint: '#6c8387',
      accent: '#67d4dc',
      accent2: '#4cc0ca',
      accentSoft: 'rgba(103, 212, 220, 0.16)',
      onAccent: '#071618',
      line: 'rgba(232, 241, 242, 0.1)',
    },
    light: {
      bg: '#f6f9f9',
      sidebar: '#eef4f5',
      panel: '#ffffff',
      panelStrong: '#eef4f5',
      surface: '#e3eeef',
      text: '#111c1e',
      muted: '#4b5e61',
      faint: '#75888b',
      accent: '#0f6d74',
      accent2: '#0b575d',
      accentSoft: 'rgba(15, 109, 116, 0.12)',
      onAccent: '#ffffff',
      line: 'rgba(17, 28, 30, 0.1)',
    },
  },
  {
    id: 'classic',
    labelEn: 'Classic',
    labelFr: 'Classique',
    dark: {
      bg: '#1b1b1f',
      sidebar: '#211f26',
      panel: '#292730',
      panelStrong: '#302d38',
      surface: '#3a3644',
      text: '#e3e2e6',
      muted: '#a6a4b0',
      faint: '#787684',
      accent: '#b0c6ff',
      accent2: '#92b0ff',
      accentSoft: 'rgba(176, 198, 255, 0.16)',
      onAccent: '#0c1b3d',
      line: 'rgba(227, 226, 230, 0.1)',
    },
    light: {
      bg: '#fefbff',
      sidebar: '#f3edf7',
      panel: '#ffffff',
      panelStrong: '#f3edf7',
      surface: '#e8e5ef',
      text: '#1b1b1f',
      muted: '#44464f',
      faint: '#757780',
      accent: '#0058ca',
      accent2: '#0046a3',
      accentSoft: 'rgba(0, 88, 202, 0.12)',
      onAccent: '#ffffff',
      line: 'rgba(27, 27, 31, 0.1)',
    },
  },
  {
    id: 'indigo',
    labelEn: 'Indigo',
    labelFr: 'Indigo',
    dark: {
      bg: '#0f1117',
      sidebar: '#151821',
      panel: '#181b24',
      panelStrong: '#1f2330',
      surface: '#282d3e',
      text: '#eef1f7',
      muted: '#9ea8be',
      faint: '#6f7990',
      accent: '#8ab4f8',
      accent2: '#6b9ff5',
      accentSoft: 'rgba(138, 180, 248, 0.16)',
      onAccent: '#09172e',
      line: 'rgba(238, 241, 247, 0.1)',
    },
    light: {
      bg: '#f5f7fc',
      sidebar: '#edf1fa',
      panel: '#ffffff',
      panelStrong: '#edf1fa',
      surface: '#e2e8f7',
      text: '#111827',
      muted: '#4b5563',
      faint: '#7b8494',
      accent: '#2563eb',
      accent2: '#1d4ed8',
      accentSoft: 'rgba(37, 99, 235, 0.12)',
      onAccent: '#ffffff',
      line: 'rgba(17, 24, 39, 0.1)',
    },
  },
  {
    id: 'lavender',
    labelEn: 'Lavender',
    labelFr: 'Violet',
    dark: {
      bg: '#15121d',
      sidebar: '#191622',
      panel: '#252131',
      panelStrong: '#2c273b',
      surface: '#352f47',
      text: '#eae6f5',
      muted: '#aba3be',
      faint: '#7d7591',
      accent: '#c6b5ff',
      accent2: '#b099ff',
      accentSoft: 'rgba(198, 181, 255, 0.16)',
      onAccent: '#1c0f40',
      line: 'rgba(234, 230, 245, 0.1)',
    },
    light: {
      bg: '#f8f6fc',
      sidebar: '#eee8f6',
      panel: '#ffffff',
      panelStrong: '#f2eef9',
      surface: '#e8e0f5',
      text: '#1c1826',
      muted: '#564f67',
      faint: '#756c89',
      accent: '#6844a0',
      accent2: '#563686',
      accentSoft: 'rgba(104, 68, 160, 0.12)',
      onAccent: '#ffffff',
      line: 'rgba(28, 24, 38, 0.1)',
    },
  },
  {
    id: 'ember',
    labelEn: 'Ember',
    labelFr: 'Ambre',
    dark: {
      bg: '#1c1510',
      sidebar: '#211913',
      panel: '#2d241d',
      panelStrong: '#362b22',
      surface: '#42352a',
      text: '#f5ece5',
      muted: '#bfa999',
      faint: '#8f796a',
      accent: '#ffbc87',
      accent2: '#ffa661',
      accentSoft: 'rgba(255, 188, 135, 0.16)',
      onAccent: '#2b1404',
      line: 'rgba(245, 236, 229, 0.1)',
    },
    light: {
      bg: '#fcf7f4',
      sidebar: '#f2e7df',
      panel: '#ffffff',
      panelStrong: '#f5ede7',
      surface: '#ece0d7',
      text: '#241912',
      muted: '#655043',
      faint: '#846c5e',
      accent: '#8a4b0d',
      accent2: '#703c0a',
      accentSoft: 'rgba(138, 75, 13, 0.12)',
      onAccent: '#ffffff',
      line: 'rgba(36, 25, 18, 0.1)',
    },
  },
  {
    id: 'anikku',
    labelEn: 'Anikku',
    labelFr: 'Anikku',
    dark: {
      bg: '#121316',
      sidebar: '#17191e',
      panel: '#1b1d22',
      panelStrong: '#23262d',
      surface: '#2b2f38',
      text: '#e3e4e9',
      muted: '#9ca1b0',
      faint: '#6f7585',
      accent: '#adc6ff',
      accent2: '#8db0ff',
      accentSoft: 'rgba(173, 198, 255, 0.16)',
      onAccent: '#0d1b38',
      line: 'rgba(227, 228, 233, 0.1)',
    },
    light: {
      bg: '#f7f8fc',
      sidebar: '#eef0f6',
      panel: '#ffffff',
      panelStrong: '#eef0f6',
      surface: '#e3e7f2',
      text: '#121316',
      muted: '#4a4f5c',
      faint: '#757b8a',
      accent: '#1d4ed8',
      accent2: '#1e40af',
      accentSoft: 'rgba(29, 78, 216, 0.12)',
      onAccent: '#ffffff',
      line: 'rgba(18, 19, 22, 0.1)',
    },
  },
  {
    id: 'amoled',
    labelEn: 'AMOLED',
    labelFr: 'AMOLED',
    dark: {
      bg: '#000000',
      sidebar: '#070707',
      panel: '#111111',
      panelStrong: '#181818',
      surface: '#222222',
      text: '#ffffff',
      muted: '#a3a3a3',
      faint: '#737373',
      accent: '#ffffff',
      accent2: '#e5e5e5',
      accentSoft: 'rgba(255, 255, 255, 0.14)',
      onAccent: '#000000',
      line: 'rgba(255, 255, 255, 0.12)',
    },
    light: {
      bg: '#ffffff',
      sidebar: '#f5f5f5',
      panel: '#ffffff',
      panelStrong: '#f2f2f2',
      surface: '#ebebeb',
      text: '#000000',
      muted: '#525252',
      faint: '#737373',
      accent: '#141414',
      accent2: '#000000',
      accentSoft: 'rgba(20, 20, 20, 0.1)',
      onAccent: '#ffffff',
      line: 'rgba(0, 0, 0, 0.1)',
    },
  },
]

const films = computed<DemoFilm[]>(() =>
  isFr.value
    ? [
        {
          id: 'sintel',
          title: 'Sintel',
          studio: 'Blender Foundation',
          license: 'CC-BY 3.0',
          duration: '0:52',
          year: '2010',
          accent: '#f59e0b',
          gradient: 'linear-gradient(135deg, #2d1414 0%, #7c2d12 52%, #141218 100%)',
          formats: 'MP4 (1080p / 720p / 480p) & MKV HD',
          subtitlesSummary: 'Sous-titres EN + FR WebVTT',
          hasMkv: true,
          desc: 'Idéal pour tester le changement de résolution, les pistes de sous-titres EN/FR, le muxing MKV FFmpeg et la lecture hors ligne.',
          projectUrl: 'https://durian.blender.org/',
          sources: [
            {
              label: 'MP4 720p',
              url: 'https://download.blender.org/durian/trailer/sintel_trailer-720p.mp4',
              browserPlayable: true,
              sizeLabel: '7.6 Mo',
            },
            {
              label: 'MP4 1080p',
              url: 'https://download.blender.org/durian/trailer/sintel_trailer-1080p.mp4',
              browserPlayable: true,
              sizeLabel: '14.6 Mo',
            },
            {
              label: 'MP4 480p',
              url: 'https://download.blender.org/durian/trailer/sintel_trailer-480p.mp4',
              browserPlayable: true,
              sizeLabel: '4.4 Mo',
            },
            {
              label: 'MKV 1080p',
              url: 'https://download.blender.org/durian/trailer/Sintel_Trailer.1080p.DivX_Plus_HD.mkv',
              browserPlayable: false,
              sizeLabel: '23.4 Mo',
            },
          ],
          subtitles: [
            { srclang: 'en', label: 'English', src: '/demo/subtitles/sintel-en.vtt' },
            { srclang: 'fr', label: 'Français', src: '/demo/subtitles/sintel-fr.vtt' },
          ],
        },
        {
          id: 'big-buck-bunny',
          title: 'Big Buck Bunny',
          studio: 'Blender Foundation',
          license: 'CC-BY 3.0',
          duration: '0:33',
          year: '2008',
          accent: '#34d399',
          gradient: 'linear-gradient(135deg, #0b261e 0%, #166549 52%, #0d1614 100%)',
          formats: '1080p / 720p / 480p HD',
          subtitlesSummary: 'Sous-titres EN + FR WebVTT',
          hasMkv: false,
          desc: 'Court-métrage léger parfait pour vérifier rapidement la file de téléchargement, pause/reprise et les sous-titres.',
          projectUrl: 'https://peach.blender.org/',
          sources: [
            {
              label: 'HD 720p',
              url: 'https://download.blender.org/peach/trailer/trailer_720p.mov',
              browserPlayable: true,
              sizeLabel: '17.8 Mo',
            },
            {
              label: 'HD 1080p',
              url: 'https://download.blender.org/peach/trailer/trailer_1080p.mov',
              browserPlayable: true,
              sizeLabel: '30.9 Mo',
            },
            {
              label: 'SD 480p',
              url: 'https://download.blender.org/peach/trailer/trailer_480p.mov',
              browserPlayable: true,
              sizeLabel: '11.1 Mo',
            },
          ],
          subtitles: [
            { srclang: 'en', label: 'English', src: '/demo/subtitles/bbb-en.vtt' },
            { srclang: 'fr', label: 'Français', src: '/demo/subtitles/bbb-fr.vtt' },
          ],
        },
        {
          id: 'elephants-dream',
          title: 'Elephants Dream',
          studio: 'Blender Foundation',
          license: 'CC-BY 2.5',
          duration: '10:58',
          year: '2006',
          accent: '#a78bfa',
          gradient: 'linear-gradient(135deg, #1b1738 0%, #43327d 52%, #0f111c 100%)',
          formats: 'Film complet 720p / 480p',
          subtitlesSummary: 'Flux direct H.264 / AAC',
          hasMkv: false,
          desc: 'Premier film libre de la fondation Blender — idéal pour tester un téléchargement long et la reprise de lecture.',
          projectUrl: 'https://orange.blender.org/',
          sources: [
            {
              label: 'Film 720p',
              url: 'https://download.blender.org/ED/elephantsdream-720-h264-st-aac.mov',
              browserPlayable: true,
              sizeLabel: '152 Mo',
            },
            {
              label: 'Film 480p',
              url: 'https://download.blender.org/ED/elephantsdream-480-h264-st-aac.mov',
              browserPlayable: true,
              sizeLabel: '88 Mo',
            },
          ],
          subtitles: [],
        },
        {
          id: 'tears-of-steel',
          title: 'Tears of Steel',
          studio: 'Blender Foundation',
          license: 'CC-BY 3.0',
          duration: '12:14',
          year: '2012',
          accent: '#67ccd8',
          gradient: 'linear-gradient(135deg, #0d2230 0%, #195570 52%, #0a141a 100%)',
          formats: 'Film complet 720p HD',
          subtitlesSummary: 'Flux direct H.264 / AAC',
          hasMkv: false,
          desc: 'Court-métrage sci-fi sous licence libre pour tester le lecteur intégré et le passage vers un lecteur externe (mpv / VLC).',
          projectUrl: 'https://mango.blender.org/',
          sources: [
            {
              label: 'Film 720p',
              url: 'https://download.blender.org/demo/movies/ToS/tears_of_steel_720p.mov',
              browserPlayable: true,
              sizeLabel: '372 Mo',
            },
          ],
          subtitles: [],
        },
      ]
    : [
        {
          id: 'sintel',
          title: 'Sintel',
          studio: 'Blender Foundation',
          license: 'CC-BY 3.0',
          duration: '0:52',
          year: '2010',
          accent: '#f59e0b',
          gradient: 'linear-gradient(135deg, #2d1414 0%, #7c2d12 52%, #141218 100%)',
          formats: 'MP4 (1080p / 720p / 480p) & HD MKV',
          subtitlesSummary: 'EN + FR WebVTT subtitles',
          hasMkv: true,
          desc: 'Best sample for testing resolution switching, EN/FR subtitles, FFmpeg MKV muxing, and offline playback.',
          projectUrl: 'https://durian.blender.org/',
          sources: [
            {
              label: 'MP4 720p',
              url: 'https://download.blender.org/durian/trailer/sintel_trailer-720p.mp4',
              browserPlayable: true,
              sizeLabel: '7.6 MB',
            },
            {
              label: 'MP4 1080p',
              url: 'https://download.blender.org/durian/trailer/sintel_trailer-1080p.mp4',
              browserPlayable: true,
              sizeLabel: '14.6 MB',
            },
            {
              label: 'MP4 480p',
              url: 'https://download.blender.org/durian/trailer/sintel_trailer-480p.mp4',
              browserPlayable: true,
              sizeLabel: '4.4 MB',
            },
            {
              label: 'MKV 1080p',
              url: 'https://download.blender.org/durian/trailer/Sintel_Trailer.1080p.DivX_Plus_HD.mkv',
              browserPlayable: false,
              sizeLabel: '23.4 MB',
            },
          ],
          subtitles: [
            { srclang: 'en', label: 'English', src: '/demo/subtitles/sintel-en.vtt' },
            { srclang: 'fr', label: 'Français', src: '/demo/subtitles/sintel-fr.vtt' },
          ],
        },
        {
          id: 'big-buck-bunny',
          title: 'Big Buck Bunny',
          studio: 'Blender Foundation',
          license: 'CC-BY 3.0',
          duration: '0:33',
          year: '2008',
          accent: '#34d399',
          gradient: 'linear-gradient(135deg, #0b261e 0%, #166549 52%, #0d1614 100%)',
          formats: '1080p / 720p / 480p HD',
          subtitlesSummary: 'EN + FR WebVTT subtitles',
          hasMkv: false,
          desc: 'Lightweight animated short ideal for quick queue, pause/resume, and subtitle track checks.',
          projectUrl: 'https://peach.blender.org/',
          sources: [
            {
              label: 'HD 720p',
              url: 'https://download.blender.org/peach/trailer/trailer_720p.mov',
              browserPlayable: true,
              sizeLabel: '17.8 MB',
            },
            {
              label: 'HD 1080p',
              url: 'https://download.blender.org/peach/trailer/trailer_1080p.mov',
              browserPlayable: true,
              sizeLabel: '30.9 MB',
            },
            {
              label: 'SD 480p',
              url: 'https://download.blender.org/peach/trailer/trailer_480p.mov',
              browserPlayable: true,
              sizeLabel: '11.1 MB',
            },
          ],
          subtitles: [
            { srclang: 'en', label: 'English', src: '/demo/subtitles/bbb-en.vtt' },
            { srclang: 'fr', label: 'Français', src: '/demo/subtitles/bbb-fr.vtt' },
          ],
        },
        {
          id: 'elephants-dream',
          title: 'Elephants Dream',
          studio: 'Blender Foundation',
          license: 'CC-BY 2.5',
          duration: '10:58',
          year: '2006',
          accent: '#a78bfa',
          gradient: 'linear-gradient(135deg, #1b1738 0%, #43327d 52%, #0f111c 100%)',
          formats: 'Full short film 720p / 480p',
          subtitlesSummary: 'Direct H.264 / AAC stream',
          hasMkv: false,
          desc: 'The Blender Foundation’s first open movie — great for testing full-length downloads and resume position.',
          projectUrl: 'https://orange.blender.org/',
          sources: [
            {
              label: 'Full Film 720p',
              url: 'https://download.blender.org/ED/elephantsdream-720-h264-st-aac.mov',
              browserPlayable: true,
              sizeLabel: '152 MB',
            },
            {
              label: 'Full Film 480p',
              url: 'https://download.blender.org/ED/elephantsdream-480-h264-st-aac.mov',
              browserPlayable: true,
              sizeLabel: '88 MB',
            },
          ],
          subtitles: [],
        },
        {
          id: 'tears-of-steel',
          title: 'Tears of Steel',
          studio: 'Blender Foundation',
          license: 'CC-BY 3.0',
          duration: '12:14',
          year: '2012',
          accent: '#67ccd8',
          gradient: 'linear-gradient(135deg, #0d2230 0%, #195570 52%, #0a141a 100%)',
          formats: 'Full short film 720p HD',
          subtitlesSummary: 'Direct H.264 / AAC stream',
          hasMkv: false,
          desc: 'Creative Commons sci-fi short film to test the built-in player and external player handoff (mpv / VLC).',
          projectUrl: 'https://mango.blender.org/',
          sources: [
            {
              label: 'Full Film 720p',
              url: 'https://download.blender.org/demo/movies/ToS/tears_of_steel_720p.mov',
              browserPlayable: true,
              sizeLabel: '372 MB',
            },
          ],
          subtitles: [],
        },
      ],
)

// Workspace shell state (mirrors real AnimeLab UI)
const activeTab = ref<NavTab>('sources')
const sidebarCollapsed = ref(false)
const activePalette = ref<PaletteId>('sarcelle')
const searchQuery = ref('')
const activeFilter = ref<FilterId>('all')
const libraryIds = ref<string[]>(['sintel'])
const autoDlIds = ref<string[]>(['sintel'])
const localIds = ref<string[]>([])
const downloadTasks = ref<DownloadTask[]>([])
const historyEntries = ref<HistoryEntry[]>([])
const toastMessage = ref<string | null>(null)
const copiedTarget = ref<'manifest' | 'marketplace' | null>(null)

// Player state (mirrors VideoPlayerModal.vue)
const activeFilmId = ref<string | null>(null)
const activeSourceIndex = ref(0)
const isTracksSheetOpen = ref(false)
const selectedSubLang = ref<string | null>(null)
const playbackRate = ref(1)
const videoEl = ref<HTMLVideoElement | null>(null)
const playerStageRef = ref<HTMLElement | null>(null)
const currentTimeSec = ref(0)
const durationSec = ref(0)
const isVideoLoading = ref(false)
const videoError = ref<string | null>(null)
const activeCues = ref<VttCue[]>([])
const cueCache = new Map<string, VttCue[]>()

const activeFilm = computed(() => films.value.find((f) => f.id === activeFilmId.value) ?? null)
const activeSource = computed(() => {
  const film = activeFilm.value
  if (!film) return null
  return film.sources[activeSourceIndex.value] ?? film.sources[0]
})

const filteredFilms = computed(() => {
  const q = searchQuery.value.trim().toLowerCase()
  return films.value.filter((f) => {
    if (activeFilter.value === 'subtitles' && f.subtitles.length === 0) return false
    if (activeFilter.value === 'mkv' && !f.hasMkv) return false
    if (!q) return true
    return (
      f.title.toLowerCase().includes(q) ||
      f.desc.toLowerCase().includes(q) ||
      f.license.toLowerCase().includes(q) ||
      f.formats.toLowerCase().includes(q)
    )
  })
})

const libraryFilms = computed(() => films.value.filter((f) => libraryIds.value.includes(f.id)))

const activeDownloadCount = computed(
  () => downloadTasks.value.filter((t) => t.status === 'downloading' || t.status === 'muxing').length,
)
const completedDownloadCount = computed(
  () => downloadTasks.value.filter((t) => t.status === 'completed').length,
)
const totalDownloadSpeed = computed(() =>
  downloadTasks.value
    .filter((t) => t.status === 'downloading')
    .reduce((acc, t) => acc + t.speedMbps, 0),
)

const currentPaletteSpec = computed(
  () => PALETTES.find((p) => p.id === activePalette.value) ?? PALETTES[0],
)

const appThemeStyle = computed(() => {
  const t = isDark.value ? currentPaletteSpec.value.dark : currentPaletteSpec.value.light
  return {
    '--al-bg': t.bg,
    '--al-sidebar': t.sidebar,
    '--al-panel': t.panel,
    '--al-panel-strong': t.panelStrong,
    '--al-surface': t.surface,
    '--al-text': t.text,
    '--al-muted': t.muted,
    '--al-faint': t.faint,
    '--al-accent': t.accent,
    '--al-accent-2': t.accent2,
    '--al-accent-soft': t.accentSoft,
    '--al-on-accent': t.onAccent,
    '--al-line': t.line,
  }
})

const currentSubtitleText = computed(() => {
  if (!selectedSubLang.value || activeCues.value.length === 0) return ''
  const t = currentTimeSec.value
  const matches = activeCues.value.filter((c) => t >= c.start && t <= c.end)
  return matches.map((c) => c.text).join('\n')
})

const tracksButtonSummary = computed(() => {
  const parts: string[] = []
  if (activeSource.value) parts.push(activeSource.value.label)
  if (selectedSubLang.value) {
    parts.push(selectedSubLang.value.toUpperCase())
  } else if (activeFilm.value?.subtitles.length) {
    parts.push(isFr.value ? 'ST: Non' : 'Sub: Off')
  }
  if (playbackRate.value !== 1) parts.push(`${playbackRate.value}×`)
  return parts.join(' · ')
})

let toastTimer: ReturnType<typeof setTimeout> | null = null
function showToast(msg: string) {
  toastMessage.value = msg
  if (toastTimer) clearTimeout(toastTimer)
  toastTimer = setTimeout(() => {
    toastMessage.value = null
  }, 2600)
}

function parseVttTime(raw: string): number {
  const parts = raw.trim().replace(',', '.').split(':')
  if (parts.length === 3) {
    return Number(parts[0]) * 3600 + Number(parts[1]) * 60 + Number(parts[2])
  }
  if (parts.length === 2) {
    return Number(parts[0]) * 60 + Number(parts[1])
  }
  return Number(raw) || 0
}

function parseVtt(content: string): VttCue[] {
  const cues: VttCue[] = []
  const blocks = content.replace(/\r/g, '').split(/\n\n+/)
  for (const block of blocks) {
    const lines = block.trim().split('\n')
    const timeIdx = lines.findIndex((l) => l.includes('-->'))
    if (timeIdx === -1) continue
    const [startRaw, endRaw] = lines[timeIdx].split('-->')
    const start = parseVttTime(startRaw)
    const end = parseVttTime(endRaw.trim().split(/\s+/)[0])
    const text = lines
      .slice(timeIdx + 1)
      .join('\n')
      .replace(/<[^>]+>/g, '')
      .trim()
    if (text) cues.push({ start, end, text })
  }
  return cues
}

async function loadSubtitleTrack(srclang: string | null) {
  selectedSubLang.value = srclang
  if (!srclang || !activeFilm.value) {
    activeCues.value = []
    return
  }
  const track = activeFilm.value.subtitles.find((s) => s.srclang === srclang)
  if (!track) {
    activeCues.value = []
    return
  }
  if (cueCache.has(track.src)) {
    activeCues.value = cueCache.get(track.src) ?? []
    return
  }
  try {
    const res = await fetch(track.src)
    if (!res.ok) return
    const text = await res.text()
    const parsed = parseVtt(text)
    cueCache.set(track.src, parsed)
    if (selectedSubLang.value === srclang) {
      activeCues.value = parsed
    }
  } catch {
    activeCues.value = []
  }
}

function formatClock(sec: number): string {
  if (!Number.isFinite(sec) || sec < 0) return '0:00'
  const total = Math.floor(sec)
  const mins = Math.floor(total / 60)
  const rem = total % 60
  return `${mins}:${rem.toString().padStart(2, '0')}`
}

function recordHistory(film: DemoFilm, sourceLabel: string, posSec = 0, durSec = 0) {
  const existingIdx = historyEntries.value.findIndex((h) => h.filmId === film.id)
  const nowLabel = new Date().toLocaleTimeString(isFr.value ? 'fr-FR' : 'en-US', {
    hour: '2-digit',
    minute: '2-digit',
  })
  const entry: HistoryEntry = {
    filmId: film.id,
    filmTitle: film.title,
    sourceLabel,
    positionSec: posSec,
    durationSec: durSec,
    playedAt: nowLabel,
  }
  if (existingIdx >= 0) {
    historyEntries.value.splice(existingIdx, 1)
  }
  historyEntries.value.unshift(entry)
}

async function selectFilm(film: DemoFilm, sourceIdx = 0) {
  activeFilmId.value = film.id
  activeSourceIndex.value = sourceIdx
  isTracksSheetOpen.value = false
  videoError.value = null
  currentTimeSec.value = 0
  durationSec.value = 0
  isVideoLoading.value = film.sources[sourceIdx]?.browserPlayable ?? false

  const preferredLang = isFr.value ? 'fr' : 'en'
  const defaultSub =
    film.subtitles.find((s) => s.srclang === preferredLang)?.srclang ??
    film.subtitles[0]?.srclang ??
    null
  void loadSubtitleTrack(defaultSub)
  recordHistory(film, film.sources[sourceIdx]?.label ?? film.formats)

  await nextTick()
  playerStageRef.value?.scrollIntoView({ behavior: 'smooth', block: 'nearest' })
  const v = videoEl.value
  if (v && film.sources[sourceIdx]?.browserPlayable) {
    v.playbackRate = playbackRate.value
    v.load()
    v.play().catch(() => {
      /* Autoplay policy fallback — user can click native Play */
    })
  }
}

async function selectSource(idx: number) {
  const prevTime = videoEl.value?.currentTime ?? 0
  activeSourceIndex.value = idx
  videoError.value = null
  const src = activeSource.value
  isVideoLoading.value = Boolean(src?.browserPlayable)
  await nextTick()
  const v = videoEl.value
  if (v && src?.browserPlayable) {
    v.playbackRate = playbackRate.value
    v.load()
    const restoreTime = () => {
      if (prevTime > 1 && Number.isFinite(v.duration) && prevTime < v.duration - 1) {
        v.currentTime = prevTime
      }
      v.play().catch(() => {})
    }
    v.addEventListener('loadedmetadata', restoreTime, { once: true })
  }
}

function setSpeed(rate: number) {
  playbackRate.value = rate
  if (videoEl.value) {
    videoEl.value.playbackRate = rate
  }
}

function closePlayer() {
  if (videoEl.value) {
    videoEl.value.pause()
  }
  isTracksSheetOpen.value = false
  activeFilmId.value = null
}

function onVideoTimeUpdate() {
  const v = videoEl.value
  if (!v) return
  currentTimeSec.value = v.currentTime
  if (Number.isFinite(v.duration) && v.duration > 0) {
    durationSec.value = v.duration
  }
  if (activeFilm.value && activeSource.value) {
    const existing = historyEntries.value.find((h) => h.filmId === activeFilm.value!.id)
    if (existing) {
      existing.positionSec = Math.floor(v.currentTime)
      if (Number.isFinite(v.duration) && v.duration > 0) {
        existing.durationSec = Math.floor(v.duration)
      }
    }
  }
}

function onVideoReady() {
  isVideoLoading.value = false
  videoError.value = null
  if (videoEl.value && Number.isFinite(videoEl.value.duration)) {
    durationSec.value = videoEl.value.duration
  }
}

function onVideoError() {
  isVideoLoading.value = false
  videoError.value = isFr.value
    ? 'Le navigateur n’a pas pu charger ce flux distant (réseau ou bloqueur tiers). Utilisez le bouton Télécharger ci-dessous ou ouvrez-le dans AnimeLab.'
    : 'The browser could not load this remote stream (network or third-party blocker). Use the Download button below or open it inside AnimeLab.'
}

function toggleLibrary(film: DemoFilm) {
  if (libraryIds.value.includes(film.id)) {
    libraryIds.value = libraryIds.value.filter((id) => id !== film.id)
    showToast(isFr.value ? `${film.title} retiré de la bibliothèque` : `Removed ${film.title} from Library`)
  } else {
    libraryIds.value = [...libraryIds.value, film.id]
    showToast(isFr.value ? `${film.title} ajouté à la bibliothèque` : `Added ${film.title} to Library`)
  }
}

function toggleAutoDl(filmId: string) {
  if (autoDlIds.value.includes(filmId)) {
    autoDlIds.value = autoDlIds.value.filter((id) => id !== filmId)
  } else {
    autoDlIds.value = [...autoDlIds.value, filmId]
  }
}

function queueDownload(film: DemoFilm) {
  const existing = downloadTasks.value.find((t) => t.filmId === film.id)
  if (existing) {
    if (existing.status === 'paused') existing.status = 'downloading'
    activeTab.value = 'downloads'
    return
  }
  const targetSource = film.hasMkv
    ? film.sources.find((s) => !s.browserPlayable) ?? film.sources[0]
    : film.sources[0]
  downloadTasks.value.unshift({
    id: `${film.id}-${Date.now()}`,
    filmId: film.id,
    filmTitle: film.title,
    formatLabel: film.hasMkv ? 'MKV 1080p · EN+FR softsub' : `${targetSource.label} · H.264/AAC`,
    sizeLabel: targetSource.sizeLabel,
    progress: 6,
    status: 'downloading',
    speedMbps: Number((9.5 + Math.random() * 6.5).toFixed(1)),
  })
  showToast(
    isFr.value
      ? `Ajouté à la file : ${film.title} (simulation FFmpeg MKV)`
      : `Queued ${film.title} (simulated FFmpeg MKV mux)`,
  )
}

function queueAllDemo() {
  for (const film of films.value) {
    if (!downloadTasks.value.some((t) => t.filmId === film.id)) {
      queueDownload(film)
    }
  }
}

function togglePauseTask(task: DownloadTask) {
  if (task.status === 'downloading') task.status = 'paused'
  else if (task.status === 'paused') task.status = 'downloading'
}

function removeTask(taskId: string) {
  downloadTasks.value = downloadTasks.value.filter((t) => t.id !== taskId)
}

function clearCompletedTasks() {
  downloadTasks.value = downloadTasks.value.filter((t) => t.status !== 'completed')
}

async function copyUrl(url: string, target: 'manifest' | 'marketplace') {
  try {
    await navigator.clipboard.writeText(url)
    copiedTarget.value = target
    showToast(isFr.value ? 'URL copiée dans le presse-papiers' : 'URL copied to clipboard')
    setTimeout(() => {
      copiedTarget.value = null
    }, 2200)
  } catch {
    /* Clipboard unavailable */
  }
}

let downloadTicker: ReturnType<typeof setInterval> | null = null
onMounted(() => {
  downloadTicker = setInterval(() => {
    for (const task of downloadTasks.value) {
      if (task.status === 'downloading') {
        task.progress = Math.min(92, task.progress + 11)
        if (task.progress >= 92) {
          task.status = 'muxing'
        }
      } else if (task.status === 'muxing') {
        task.progress = 100
        task.status = 'completed'
        if (!localIds.value.includes(task.filmId)) {
          localIds.value = [...localIds.value, task.filmId]
        }
        if (!libraryIds.value.includes(task.filmId)) {
          libraryIds.value = [...libraryIds.value, task.filmId]
        }
      }
    }
  }, 650)
})

onBeforeUnmount(() => {
  if (downloadTicker) clearInterval(downloadTicker)
  if (toastTimer) clearTimeout(toastTimer)
})

watch(isFr, () => {
  if (activeFilm.value && selectedSubLang.value) {
    const preferred = isFr.value ? 'fr' : 'en'
    if (activeFilm.value.subtitles.some((s) => s.srclang === preferred)) {
      void loadSubtitleTrack(preferred)
    }
  }
})
</script>

<template>
  <div class="al-demo-page">
    <!-- Compact legal & scope banner above the live AnimeLab workspace -->
    <section class="al-demo-lead">
      <div class="al-demo-pills">
        <span class="al-lead-pill">
          <ShieldCheck :size="14" aria-hidden="true" />
          {{ isFr ? '100 % libre de droits · Creative Commons CC-BY' : '100% Legal & Open · Creative Commons CC-BY' }}
        </span>
        <span class="al-lead-pill al-lead-pill-muted">
          {{ isFr ? 'Aperçu interactif de l’interface AnimeLab v2.0.0' : 'Interactive AnimeLab v2.0.0 UI Preview' }}
        </span>
      </div>
      <p class="al-lead-desc">
        {{
          isFr
            ? 'Testez directement les éléments d’interface d’AnimeLab dans votre navigateur : lancez un film libre Blender avec ses sous-titres EN/FR, simulez la file de téléchargement FFmpeg MKV, parcourez la bibliothèque ou changez de palette en direct.'
            : 'Try real AnimeLab interface workflows right in your browser: play Creative Commons Blender films with live EN/FR subtitles, test the FFmpeg MKV download queue, organize your library, or switch live palettes.'
        }}
      </p>
    </section>

    <!-- AUTHENTIC ANIMELAB WORKSPACE SANDBOX -->
    <section
      class="al-app-frame"
      :class="{ 'is-collapsed': sidebarCollapsed }"
      :style="appThemeStyle"
      data-testid="animelab-demo-workspace"
    >
      <!-- Left AppSidebar (mirrors frontend/src/components/AppSidebar.vue) -->
      <aside class="al-sidebar" :aria-label="isFr ? 'Navigation AnimeLab' : 'AnimeLab navigation'">
        <div class="al-sidebar-top">
          <button type="button" class="al-brand-mark" @click="activeTab = 'sources'">
            <img src="/img/icon-192.png" alt="AnimeLab" class="al-brand-logo" />
            <span v-if="!sidebarCollapsed" class="al-brand-text">Anime<span>Lab</span></span>
          </button>
          <button
            type="button"
            class="al-icon-btn"
            :title="sidebarCollapsed ? (isFr ? 'Déplier la barre' : 'Expand sidebar') : (isFr ? 'Réduire la barre' : 'Collapse sidebar')"
            :aria-label="sidebarCollapsed ? 'Expand sidebar' : 'Collapse sidebar'"
            @click="sidebarCollapsed = !sidebarCollapsed"
          >
            <PanelLeftOpen v-if="sidebarCollapsed" :size="16" aria-hidden="true" />
            <PanelLeftClose v-else :size="16" aria-hidden="true" />
          </button>
        </div>

        <nav class="al-sidebar-nav">
          <div class="al-nav-group">
            <span v-if="!sidebarCollapsed" class="al-nav-label">{{ isFr ? 'Principal' : 'Main' }}</span>
            <button
              type="button"
              class="al-nav-item"
              :class="{ active: activeTab === 'library' }"
              data-testid="demo-nav-library"
              @click="activeTab = 'library'"
            >
              <Library :size="17" aria-hidden="true" />
              <span v-if="!sidebarCollapsed">{{ isFr ? 'Bibliothèque' : 'Library' }}</span>
              <span v-if="!sidebarCollapsed && libraryIds.length" class="al-nav-count">{{ libraryIds.length }}</span>
            </button>
            <button
              type="button"
              class="al-nav-item"
              :class="{ active: activeTab === 'history' }"
              data-testid="demo-nav-history"
              @click="activeTab = 'history'"
            >
              <History :size="17" aria-hidden="true" />
              <span v-if="!sidebarCollapsed">{{ isFr ? 'Historique' : 'History' }}</span>
              <span v-if="!sidebarCollapsed && historyEntries.length" class="al-nav-count">{{ historyEntries.length }}</span>
            </button>
          </div>

          <div class="al-nav-group">
            <span v-if="!sidebarCollapsed" class="al-nav-label">{{ isFr ? 'Découverte' : 'Discovery' }}</span>
            <button
              type="button"
              class="al-nav-item"
              :class="{ active: activeTab === 'sources' }"
              data-testid="demo-nav-sources"
              @click="activeTab = 'sources'"
            >
              <Compass :size="17" aria-hidden="true" />
              <span v-if="!sidebarCollapsed">Sources</span>
            </button>
            <button
              type="button"
              class="al-nav-item"
              :class="{ active: activeTab === 'extensions' }"
              data-testid="demo-nav-extensions"
              @click="activeTab = 'extensions'"
            >
              <Puzzle :size="17" aria-hidden="true" />
              <span v-if="!sidebarCollapsed">Extensions</span>
            </button>
          </div>

          <div class="al-nav-group">
            <span v-if="!sidebarCollapsed" class="al-nav-label">Application</span>
            <button
              type="button"
              class="al-nav-item"
              :class="{ active: activeTab === 'downloads' }"
              data-testid="demo-nav-downloads"
              @click="activeTab = 'downloads'"
            >
              <Download :size="17" aria-hidden="true" />
              <span v-if="!sidebarCollapsed">{{ isFr ? 'Téléchargements' : 'Downloads' }}</span>
              <span v-if="!sidebarCollapsed && downloadTasks.length" class="al-nav-badge">
                {{ activeDownloadCount || downloadTasks.length }}
              </span>
            </button>
            <button
              type="button"
              class="al-nav-item"
              :class="{ active: activeTab === 'appearance' }"
              data-testid="demo-nav-appearance"
              @click="activeTab = 'appearance'"
            >
              <Palette :size="17" aria-hidden="true" />
              <span v-if="!sidebarCollapsed">{{ isFr ? 'Apparence' : 'Appearance' }}</span>
            </button>
          </div>
        </nav>
      </aside>

      <!-- Main Column (Topbar + Active View + Theater Player) -->
      <div class="al-workspace-main">
        <!-- AppTopbar (mirrors frontend/src/components/AppTopbar.vue) -->
        <header class="al-topbar">
          <div class="al-search-box">
            <Search :size="15" class="al-search-ico" aria-hidden="true" />
            <input
              v-model="searchQuery"
              type="search"
              :placeholder="isFr ? 'Rechercher Sintel, Big Buck Bunny, CC-BY…' : 'Search Sintel, Big Buck Bunny, CC-BY…'"
              :aria-label="isFr ? 'Rechercher dans la démo' : 'Search demo catalog'"
              @focus="activeTab = 'sources'"
            />
            <kbd class="al-kbd">Ctrl K</kbd>
          </div>

          <div class="al-topbar-right">
            <div class="al-swatch-row" :title="isFr ? 'Changer de palette AnimeLab' : 'Switch AnimeLab palette'">
              <button
                v-for="p in PALETTES.slice(0, 5)"
                :key="p.id"
                type="button"
                class="al-swatch-dot"
                :class="{ active: activePalette === p.id }"
                :style="{ background: isDark ? p.dark.accent : p.light.accent }"
                :aria-label="isFr ? p.labelFr : p.labelEn"
                :title="isFr ? p.labelFr : p.labelEn"
                @click="activePalette = p.id"
              />
            </div>

            <button
              type="button"
              class="al-topbar-dl-btn"
              :class="{ active: activeTab === 'downloads' }"
              @click="activeTab = 'downloads'"
            >
              <Download :size="15" aria-hidden="true" />
              <span class="al-hide-xs">{{ isFr ? 'File' : 'Queue' }}</span>
              <span v-if="downloadTasks.length" class="al-dl-count">{{ downloadTasks.length }}</span>
            </button>
          </div>
        </header>

        <!-- Toast notification inside workspace -->
        <div v-if="toastMessage" class="al-workspace-toast" role="status">
          <Check :size="14" aria-hidden="true" />
          <span>{{ toastMessage }}</span>
        </div>

        <!-- INTEGRATED ANIMELAB VIDEO PLAYER (mirrors VideoPlayerModal.vue) -->
        <section
          v-if="activeFilm && activeSource"
          ref="playerStageRef"
          class="al-player-modal"
          data-testid="demo-active-player"
        >
          <div class="al-player-header">
            <div class="al-player-title-col">
              <div class="al-player-title-row">
                <h2>{{ activeFilm.title }}</h2>
                <span v-if="localIds.includes(activeFilm.id)" class="al-local-badge">
                  <HardDrive :size="12" aria-hidden="true" />
                  Local
                </span>
                <span class="al-media-pill">
                  {{ activeSource.label }} · {{ activeSource.sizeLabel }}
                </span>
              </div>
              <span class="al-player-sub">
                {{ activeFilm.license }} · {{ activeFilm.studio }} ({{ activeFilm.year }})
                <template v-if="durationSec > 0">
                  · {{ formatClock(currentTimeSec) }} / {{ formatClock(durationSec) }}
                </template>
              </span>
            </div>

            <div class="al-player-header-actions">
              <div class="al-tracks-wrap">
                <button
                  type="button"
                  class="al-btn-sec"
                  :class="{ active: isTracksSheetOpen }"
                  data-testid="demo-tracks-btn"
                  :aria-expanded="isTracksSheetOpen"
                  @click="isTracksSheetOpen = !isTracksSheetOpen"
                >
                  <Subtitles :size="15" aria-hidden="true" />
                  <span>{{ tracksButtonSummary }}</span>
                  <ChevronDown :size="14" aria-hidden="true" />
                </button>

                <!-- Authentic AnimeLab Tracks / Subtitles / Quality / Speed Popover Sheet -->
                <div
                  v-if="isTracksSheetOpen"
                  class="al-tracks-sheet"
                  role="dialog"
                  data-testid="demo-tracks-sheet"
                >
                  <div class="al-sheet-head">
                    <span>
                      <SlidersHorizontal :size="14" aria-hidden="true" />
                      {{ isFr ? 'Pistes, Qualité & Vitesse' : 'Tracks, Quality & Speed' }}
                    </span>
                    <button type="button" class="al-icon-btn-sm" @click="isTracksSheetOpen = false">
                      <X :size="14" aria-hidden="true" />
                    </button>
                  </div>

                  <div class="al-sheet-section">
                    <div class="al-sheet-label">{{ isFr ? 'Qualité / Conteneur' : 'Quality / Container' }}</div>
                    <div class="al-sheet-list">
                      <button
                        v-for="(src, idx) in activeFilm.sources"
                        :key="src.url"
                        type="button"
                        class="al-sheet-row"
                        :class="{ active: idx === activeSourceIndex }"
                        @click="selectSource(idx)"
                      >
                        <span>{{ src.label }} <small>({{ src.sizeLabel }})</small></span>
                        <Check v-if="idx === activeSourceIndex" :size="14" aria-hidden="true" />
                      </button>
                    </div>
                  </div>

                  <div v-if="activeFilm.subtitles.length" class="al-sheet-section">
                    <div class="al-sheet-label">{{ isFr ? 'Sous-titres WebVTT' : 'WebVTT Subtitles' }}</div>
                    <div class="al-sheet-list">
                      <button
                        type="button"
                        class="al-sheet-row"
                        :class="{ active: selectedSubLang === null }"
                        @click="loadSubtitleTrack(null)"
                      >
                        <span>{{ isFr ? 'Désactivés' : 'Off' }}</span>
                        <Check v-if="selectedSubLang === null" :size="14" aria-hidden="true" />
                      </button>
                      <button
                        v-for="sub in activeFilm.subtitles"
                        :key="sub.srclang"
                        type="button"
                        class="al-sheet-row"
                        :class="{ active: selectedSubLang === sub.srclang }"
                        @click="loadSubtitleTrack(sub.srclang)"
                      >
                        <span>{{ sub.label }}</span>
                        <Check v-if="selectedSubLang === sub.srclang" :size="14" aria-hidden="true" />
                      </button>
                    </div>
                  </div>

                  <div class="al-sheet-section">
                    <div class="al-sheet-label">
                      <Gauge :size="13" aria-hidden="true" />
                      {{ isFr ? 'Vitesse de lecture' : 'Playback speed' }}
                    </div>
                    <div class="al-speed-grid">
                      <button
                        v-for="rate in [0.75, 1, 1.25, 1.5, 2]"
                        :key="rate"
                        type="button"
                        class="al-speed-chip"
                        :class="{ active: playbackRate === rate }"
                        @click="setSpeed(rate)"
                      >
                        {{ rate }}×
                      </button>
                    </div>
                  </div>
                </div>
              </div>

              <button
                type="button"
                class="al-btn-sec al-hide-xs"
                @click="queueDownload(activeFilm)"
              >
                <Download :size="14" aria-hidden="true" />
                <span>{{ isFr ? 'Simuler MKV' : 'Queue MKV' }}</span>
              </button>

              <button
                type="button"
                class="al-icon-btn"
                :title="isFr ? 'Fermer le lecteur' : 'Close player'"
                :aria-label="isFr ? 'Fermer le lecteur' : 'Close player'"
                @click="closePlayer"
              >
                <X :size="17" aria-hidden="true" />
              </button>
            </div>
          </div>

          <!-- 16:9 Cinema Stage (NO crossorigin attribute so download.blender.org plays natively!) -->
          <div class="al-player-stage">
            <template v-if="activeSource.browserPlayable">
              <video
                ref="videoEl"
                :key="`${activeFilm.id}-${activeSource.url}`"
                :src="activeSource.url"
                controls
                playsinline
                preload="metadata"
                class="al-video-el"
                @loadstart="isVideoLoading = true"
                @loadedmetadata="onVideoReady"
                @canplay="onVideoReady"
                @playing="onVideoReady"
                @waiting="isVideoLoading = true"
                @timeupdate="onVideoTimeUpdate"
                @error="onVideoError"
              />

              <!-- Live AnimeLab WebVTT subtitle overlay (fetched same-origin, zero CORS issues) -->
              <div
                v-if="currentSubtitleText"
                class="al-sub-overlay"
                data-testid="demo-subtitle-overlay"
              >
                <span>{{ currentSubtitleText }}</span>
              </div>

              <div v-if="isVideoLoading && !videoError" class="al-video-loading">
                <span class="al-spinner" aria-hidden="true" />
                <span>{{ isFr ? 'Chargement du flux Blender…' : 'Buffering Blender stream…' }}</span>
              </div>

              <div v-if="videoError" class="al-video-error">
                <p>{{ videoError }}</p>
                <a :href="activeSource.url" target="_blank" rel="noopener noreferrer" class="al-btn-accent">
                  <Download :size="14" aria-hidden="true" />
                  {{ isFr ? 'Ouvrir / Télécharger le fichier' : 'Open / Download video file' }}
                </a>
              </div>
            </template>

            <div v-else class="al-mkv-notice">
              <Film :size="28" aria-hidden="true" />
              <p>
                {{
                  isFr
                    ? 'Les navigateurs web ne décodent pas nativement le conteneur MKV : téléchargez ce fichier ou ouvrez-le dans le lecteur MKV intégré d’AnimeLab (Desktop / Android).'
                    : 'Web browsers cannot natively decode MKV containers: download this file directly or play it inside AnimeLab’s built-in multi-track MKV player (Desktop / Android).'
                }}
              </p>
              <a :href="activeSource.url" target="_blank" rel="noopener noreferrer" class="al-btn-accent">
                <Download :size="15" aria-hidden="true" />
                {{ isFr ? 'Télécharger le fichier MKV (23.4 Mo)' : 'Download MKV file (23.4 MB)' }}
              </a>
            </div>
          </div>

          <!-- Quick controls strip below video -->
          <div class="al-player-bar">
            <div class="al-bar-chips">
              <span class="al-bar-lbl">{{ isFr ? 'Qualité :' : 'Quality:' }}</span>
              <button
                v-for="(src, idx) in activeFilm.sources"
                :key="src.url"
                type="button"
                class="al-chip"
                :class="{ active: idx === activeSourceIndex }"
                @click="selectSource(idx)"
              >
                {{ src.label }}
              </button>
            </div>

            <div class="al-bar-right">
              <div v-if="activeFilm.subtitles.length" class="al-bar-chips">
                <span class="al-bar-lbl">{{ isFr ? 'ST :' : 'Sub:' }}</span>
                <button
                  type="button"
                  class="al-chip"
                  :class="{ active: selectedSubLang === null }"
                  @click="loadSubtitleTrack(null)"
                >
                  {{ isFr ? 'Non' : 'Off' }}
                </button>
                <button
                  v-for="sub in activeFilm.subtitles"
                  :key="sub.srclang"
                  type="button"
                  class="al-chip"
                  :class="{ active: selectedSubLang === sub.srclang }"
                  @click="loadSubtitleTrack(sub.srclang)"
                >
                  {{ sub.srclang.toUpperCase() }}
                </button>
              </div>

              <a
                :href="activeSource.url"
                target="_blank"
                rel="noopener noreferrer"
                class="al-bar-link"
              >
                <Download :size="13" aria-hidden="true" />
                {{ isFr ? 'Fichier' : 'File' }}
              </a>
              <a
                :href="activeFilm.projectUrl"
                target="_blank"
                rel="noopener noreferrer"
                class="al-bar-link"
              >
                <ExternalLink :size="13" aria-hidden="true" />
                Blender
              </a>
            </div>
          </div>
        </section>

        <!-- VIEW 1: SOURCES (Catalog with authentic PosterCard grid) -->
        <div v-if="activeTab === 'sources'" class="al-view-body">
          <div class="al-view-head">
            <div>
              <div class="al-source-kicker">
                <Compass :size="13" aria-hidden="true" />
                <span>{{ isFr ? 'Source Seanime active' : 'Active Seanime Source' }}</span>
              </div>
              <h3>Open Animation Demo (CC-BY)</h3>
            </div>

            <div class="al-filter-row">
              <button
                type="button"
                class="al-chip"
                :class="{ active: activeFilter === 'all' }"
                @click="activeFilter = 'all'"
              >
                {{ isFr ? 'Tous (4)' : 'All (4)' }}
              </button>
              <button
                type="button"
                class="al-chip"
                :class="{ active: activeFilter === 'subtitles' }"
                @click="activeFilter = 'subtitles'"
              >
                {{ isFr ? 'Sous-titres EN/FR' : 'EN/FR Subtitles' }}
              </button>
              <button
                type="button"
                class="al-chip"
                :class="{ active: activeFilter === 'mkv' }"
                @click="activeFilter = 'mkv'"
              >
                {{ isFr ? 'Échantillon MKV' : 'MKV Sample' }}
              </button>
            </div>
          </div>

          <div class="al-poster-grid">
            <article
              v-for="film in filteredFilms"
              :key="film.id"
              class="al-poster-card"
              :class="{ 'is-playing': activeFilmId === film.id }"
              :data-testid="`demo-film-card-${film.id}`"
            >
              <!-- Clickable Poster Media (mirrors PosterCard.vue) -->
              <div
                class="al-poster-media"
                role="button"
                tabindex="0"
                :style="{ background: film.gradient }"
                :aria-label="`${isFr ? 'Lire' : 'Play'} ${film.title}`"
                @click="selectFilm(film)"
                @keydown.enter.prevent="selectFilm(film)"
                @keydown.space.prevent="selectFilm(film)"
              >
                <div class="al-poster-orb" :style="{ background: film.accent }" aria-hidden="true" />

                <div class="al-poster-top-row">
                  <span class="al-poster-pill">{{ film.license }}</span>
                  <span v-if="localIds.includes(film.id)" class="al-poster-local">
                    <HardDrive :size="11" aria-hidden="true" />
                    Local
                  </span>
                  <span v-else-if="libraryIds.includes(film.id)" class="al-poster-lib">
                    <BookmarkCheck :size="11" aria-hidden="true" />
                    {{ isFr ? 'Biblio' : 'Saved' }}
                  </span>
                </div>

                <div class="al-play-circle" :class="{ active: activeFilmId === film.id }">
                  <Play :size="20" aria-hidden="true" />
                </div>

                <div class="al-poster-scrim">
                  <span class="al-scrim-chip">{{ film.duration }}</span>
                  <span v-if="film.subtitles.length" class="al-scrim-chip al-scrim-accent">EN · FR</span>
                  <span v-if="film.hasMkv" class="al-scrim-chip">MKV</span>
                </div>
              </div>

              <!-- Card Body -->
              <div class="al-poster-body" @click="selectFilm(film)">
                <div class="al-poster-title-row">
                  <h4>{{ film.title }}</h4>
                  <span class="al-poster-year">{{ film.year }}</span>
                </div>
                <p class="al-poster-desc">{{ film.desc }}</p>
              </div>

              <!-- Card Action Footer -->
              <div class="al-poster-footer">
                <button
                  type="button"
                  class="al-btn-accent al-btn-grow"
                  @click="selectFilm(film)"
                >
                  <Play :size="13" aria-hidden="true" />
                  <span>
                    {{
                      activeFilmId === film.id
                        ? isFr
                          ? 'En lecture'
                          : 'Playing'
                        : isFr
                          ? 'Lire'
                          : 'Watch'
                    }}
                  </span>
                </button>
                <button
                  type="button"
                  class="al-icon-action"
                  :class="{ active: libraryIds.includes(film.id) }"
                  :title="libraryIds.includes(film.id) ? (isFr ? 'Dans la bibliothèque' : 'In Library') : (isFr ? 'Ajouter à la bibliothèque' : 'Add to Library')"
                  :aria-label="isFr ? 'Bibliothèque' : 'Library'"
                  @click="toggleLibrary(film)"
                >
                  <BookmarkCheck v-if="libraryIds.includes(film.id)" :size="15" aria-hidden="true" />
                  <Bookmark v-else :size="15" aria-hidden="true" />
                </button>
                <button
                  type="button"
                  class="al-icon-action"
                  :title="isFr ? 'Simuler téléchargement FFmpeg MKV' : 'Queue simulated FFmpeg MKV download'"
                  :aria-label="isFr ? 'Télécharger' : 'Download'"
                  @click="queueDownload(film)"
                >
                  <Download :size="15" aria-hidden="true" />
                </button>
              </div>
            </article>
          </div>
        </div>

        <!-- VIEW 2: LIBRARY (mirrors AnimeLab LibraryView) -->
        <div v-else-if="activeTab === 'library'" class="al-view-body" data-testid="demo-view-library">
          <div class="al-view-head">
            <div>
              <h3>{{ isFr ? 'Bibliothèque locale' : 'Offline Library' }}</h3>
              <p class="al-view-sub">
                {{
                  isFr
                    ? 'Vos titres suivis, l’état Auto-DL et les fichiers disponibles hors ligne.'
                    : 'Your saved titles, Auto-DL status, and locally muxed offline files.'
                }}
              </p>
            </div>
            <button type="button" class="al-btn-sec" @click="activeTab = 'sources'">
              <Compass :size="14" aria-hidden="true" />
              {{ isFr ? 'Parcourir la démo' : 'Browse Demo Source' }}
            </button>
          </div>

          <div v-if="libraryFilms.length === 0" class="al-empty-box">
            <Library :size="30" aria-hidden="true" />
            <p>{{ isFr ? 'Aucun titre enregistré. Cliquez sur l’icône marque-page d’un film.' : 'No saved titles yet. Bookmark any film from Sources.' }}</p>
          </div>

          <div v-else class="al-poster-grid">
            <article v-for="film in libraryFilms" :key="film.id" class="al-poster-card">
              <div
                class="al-poster-media"
                role="button"
                tabindex="0"
                :style="{ background: film.gradient }"
                @click="selectFilm(film)"
              >
                <div class="al-poster-orb" :style="{ background: film.accent }" aria-hidden="true" />
                <div class="al-poster-top-row">
                  <span v-if="localIds.includes(film.id)" class="al-poster-local">
                    <HardDrive :size="11" aria-hidden="true" />
                    {{ isFr ? 'Hors ligne' : 'Offline' }}
                  </span>
                  <span v-else class="al-poster-pill">{{ film.license }}</span>
                  <button
                    type="button"
                    class="al-autodl-pill"
                    :class="{ on: autoDlIds.includes(film.id) }"
                    @click.stop="toggleAutoDl(film.id)"
                  >
                    Auto-DL {{ autoDlIds.includes(film.id) ? 'ON' : 'OFF' }}
                  </button>
                </div>
                <div class="al-play-circle">
                  <Play :size="20" aria-hidden="true" />
                </div>
                <div class="al-poster-scrim">
                  <span class="al-scrim-chip">{{ film.duration }}</span>
                  <span v-if="film.hasMkv" class="al-scrim-chip al-scrim-accent">MKV</span>
                </div>
              </div>
              <div class="al-poster-body">
                <h4>{{ film.title }}</h4>
                <p class="al-poster-desc">{{ film.formats }}</p>
              </div>
              <div class="al-poster-footer">
                <button type="button" class="al-btn-accent al-btn-grow" @click="selectFilm(film)">
                  <Play :size="13" aria-hidden="true" />
                  <span>{{ localIds.includes(film.id) ? (isFr ? 'Lire local' : 'Play Local') : (isFr ? 'Lire' : 'Watch') }}</span>
                </button>
                <button type="button" class="al-icon-action" @click="toggleLibrary(film)">
                  <Trash2 :size="14" aria-hidden="true" />
                </button>
              </div>
            </article>
          </div>
        </div>

        <!-- VIEW 3: DOWNLOADS (mirrors DownloadDrawer.vue) -->
        <div v-else-if="activeTab === 'downloads'" class="al-view-body" data-testid="demo-view-downloads">
          <div class="al-view-head">
            <div>
              <h3>{{ isFr ? 'File de téléchargement & Muxing FFmpeg' : 'Download Queue & FFmpeg Muxing' }}</h3>
              <p class="al-view-sub">
                {{
                  isFr
                    ? 'Simulation fidèle du gestionnaire de téléchargement multi-pistes d’AnimeLab (sans téléchargement disque réel dans le navigateur).'
                    : 'Interactive simulation of AnimeLab’s multi-track MKV download manager (no disk writes inside your browser).'
                }}
              </p>
            </div>
            <div class="al-dl-head-actions">
              <button type="button" class="al-btn-accent" @click="queueAllDemo">
                <Download :size="14" aria-hidden="true" />
                {{ isFr ? 'Mettre les 4 films en file' : 'Queue all 4 films' }}
              </button>
              <button
                v-if="completedDownloadCount > 0"
                type="button"
                class="al-btn-sec"
                @click="clearCompletedTasks"
              >
                {{ isFr ? 'Nettoyer terminés' : 'Clear completed' }}
              </button>
            </div>
          </div>

          <div class="al-dl-stats">
            <div class="al-stat-box">
              <span>{{ isFr ? 'En cours' : 'In progress' }}</span>
              <strong>{{ activeDownloadCount }}</strong>
            </div>
            <div class="al-stat-box">
              <span>{{ isFr ? 'Débit' : 'Speed' }}</span>
              <strong>{{ totalDownloadSpeed.toFixed(1) }} MB/s</strong>
            </div>
            <div class="al-stat-box">
              <span>{{ isFr ? 'Terminés (Local)' : 'Completed (Local)' }}</span>
              <strong>{{ completedDownloadCount }}</strong>
            </div>
          </div>

          <div v-if="downloadTasks.length === 0" class="al-empty-box">
            <Download :size="30" aria-hidden="true" />
            <p>
              {{
                isFr
                  ? 'La file est vide. Cliquez sur « Mettre les 4 films en file » ou sur le bouton de téléchargement d’une carte.'
                  : 'No active downloads. Click “Queue all 4 films” above or tap the download button on any film card.'
              }}
            </p>
          </div>

          <div v-else class="al-task-list">
            <div v-for="task in downloadTasks" :key="task.id" class="al-task-card">
              <div class="al-task-top">
                <div>
                  <strong>{{ task.filmTitle }}</strong>
                  <span class="al-task-meta">{{ task.formatLabel }} · {{ task.sizeLabel }}</span>
                </div>
                <span class="al-status-pill" :class="`st-${task.status}`">
                  {{
                    task.status === 'downloading'
                      ? isFr
                        ? 'Téléchargement'
                        : 'Downloading'
                      : task.status === 'muxing'
                        ? isFr
                          ? 'Muxing FFmpeg MKV…'
                          : 'FFmpeg MKV muxing…'
                        : task.status === 'paused'
                          ? isFr
                            ? 'En pause'
                            : 'Paused'
                          : isFr
                            ? 'Prêt hors ligne'
                            : 'Ready offline'
                  }}
                </span>
              </div>

              <div class="al-progress-track">
                <div class="al-progress-fill" :style="{ width: `${task.progress}%` }" />
              </div>

              <div class="al-task-bottom">
                <span>
                  {{ task.progress }}%
                  <template v-if="task.status === 'downloading'"> · {{ task.speedMbps }} MB/s</template>
                </span>
                <div class="al-task-btns">
                  <button
                    v-if="task.status === 'downloading' || task.status === 'paused'"
                    type="button"
                    class="al-icon-btn-sm"
                    @click="togglePauseTask(task)"
                  >
                    <Pause v-if="task.status === 'downloading'" :size="13" aria-hidden="true" />
                    <Play v-else :size="13" aria-hidden="true" />
                  </button>
                  <button
                    v-if="task.status === 'completed'"
                    type="button"
                    class="al-btn-accent-sm"
                    @click="selectFilm(films.find((f) => f.id === task.filmId)!)"
                  >
                    <Play :size="12" aria-hidden="true" />
                    {{ isFr ? 'Lire local' : 'Play Local' }}
                  </button>
                  <button type="button" class="al-icon-btn-sm" @click="removeTask(task.id)">
                    <X :size="13" aria-hidden="true" />
                  </button>
                </div>
              </div>
            </div>
          </div>
        </div>

        <!-- VIEW 4: HISTORY -->
        <div v-else-if="activeTab === 'history'" class="al-view-body" data-testid="demo-view-history">
          <div class="al-view-head">
            <div>
              <h3>{{ isFr ? 'Historique de lecture' : 'Watch History' }}</h3>
              <p class="al-view-sub">
                {{
                  isFr
                    ? 'AnimeLab mémorise automatiquement la position exacte de reprise de chaque épisode.'
                    : 'AnimeLab automatically remembers the exact resume position for every watched episode.'
                }}
              </p>
            </div>
          </div>

          <div v-if="historyEntries.length === 0" class="al-empty-box">
            <Clock :size="30" aria-hidden="true" />
            <p>{{ isFr ? 'Lancez un film depuis Sources pour le voir apparaître ici.' : 'Play any film from Sources to record watch history here.' }}</p>
          </div>

          <div v-else class="al-task-list">
            <div v-for="entry in historyEntries" :key="entry.filmId" class="al-task-card">
              <div class="al-task-top">
                <div>
                  <strong>{{ entry.filmTitle }}</strong>
                  <span class="al-task-meta">
                    {{ entry.sourceLabel }} · {{ entry.playedAt }}
                    <template v-if="entry.durationSec > 0">
                      · {{ formatClock(entry.positionSec) }} / {{ formatClock(entry.durationSec) }}
                    </template>
                  </span>
                </div>
                <button
                  type="button"
                  class="al-btn-accent-sm"
                  @click="selectFilm(films.find((f) => f.id === entry.filmId)!)"
                >
                  <Play :size="12" aria-hidden="true" />
                  {{ isFr ? 'Reprendre' : 'Resume' }}
                </button>
              </div>
            </div>
          </div>
        </div>

        <!-- VIEW 5: EXTENSIONS (mirrors SeanimeExtensionsPanel.vue) -->
        <div v-else-if="activeTab === 'extensions'" class="al-view-body" data-testid="demo-view-extensions">
          <div class="al-view-head">
            <div>
              <h3>{{ isFr ? 'Extensions installées (Seanime V8)' : 'Installed Extensions (Seanime V8)' }}</h3>
              <p class="al-view-sub">
                {{
                  isFr
                    ? 'AnimeLab arrive volontairement vide. Ce fournisseur de démonstration CC-BY est exécuté localement dans le moteur JavaScript V8 intégré.'
                    : 'AnimeLab ships empty on purpose. This CC-BY demo provider runs locally inside AnimeLab’s embedded V8 JavaScript runtime.'
                }}
              </p>
            </div>
          </div>

          <div class="al-ext-card">
            <div class="al-ext-main">
              <img src="/img/icon-192.png" alt="Open Animation Demo" class="al-ext-icon" />
              <div>
                <div class="al-ext-title-row">
                  <strong>Open Animation Demo (CC-BY)</strong>
                  <span class="al-status-pill st-completed">v1.0.0 · Active</span>
                </div>
                <p class="al-task-meta">
                  {{
                    isFr
                      ? 'Fournisseur Seanime officiel · 4 films Blender Foundation · Sous-titres WebVTT EN/FR'
                      : 'Official Seanime JS provider · 4 Blender Foundation open films · EN/FR WebVTT subtitles'
                  }}
                </p>
              </div>
            </div>
            <div class="al-ext-actions">
              <button type="button" class="al-btn-sec" @click="copyUrl(MANIFEST_URL, 'manifest')">
                <Copy :size="13" aria-hidden="true" />
                {{ copiedTarget === 'manifest' ? (isFr ? 'Copié' : 'Copied') : (isFr ? 'Copier manifeste' : 'Copy manifest') }}
              </button>
              <button type="button" class="al-btn-accent-sm" @click="activeTab = 'sources'">
                <Compass :size="13" aria-hidden="true" />
                {{ isFr ? 'Ouvrir le catalogue' : 'Open catalog' }}
              </button>
            </div>
          </div>
        </div>

        <!-- VIEW 6: APPEARANCE (mirrors ThemePicker.vue 7 palettes) -->
        <div v-else-if="activeTab === 'appearance'" class="al-view-body" data-testid="demo-view-appearance">
          <div class="al-view-head">
            <div>
              <h3>{{ isFr ? 'Palettes d’apparence AnimeLab' : 'AnimeLab Appearance Palettes' }}</h3>
              <p class="al-view-sub">
                {{
                  isFr
                    ? 'Cliquez sur une palette pour l’appliquer instantanément à cet espace de démonstration (adaptée au mode Sombre/Clair du site).'
                    : 'Click any palette to apply it live to this workspace preview (automatically adapts to the site’s Dark/Light mode).'
                }}
              </p>
            </div>
          </div>

          <div class="al-palette-grid">
            <button
              v-for="p in PALETTES"
              :key="p.id"
              type="button"
              class="al-palette-card"
              :class="{ active: activePalette === p.id }"
              @click="activePalette = p.id"
            >
              <span
                class="al-palette-mini"
                :style="{
                  background: isDark ? p.dark.bg : p.light.bg,
                  borderColor: isDark ? p.dark.line : p.light.line,
                }"
              >
                <span class="al-mini-side" :style="{ background: isDark ? p.dark.sidebar : p.light.sidebar }" />
                <span class="al-mini-content">
                  <span class="al-mini-bar" :style="{ background: isDark ? p.dark.accent : p.light.accent }" />
                  <span class="al-mini-cards">
                    <i :style="{ background: isDark ? p.dark.panel : p.light.panel }" />
                    <i :style="{ background: isDark ? p.dark.panel : p.light.panel }" />
                  </span>
                </span>
              </span>
              <span class="al-palette-name">
                {{ isFr ? p.labelFr : p.labelEn }}
                <Check v-if="activePalette === p.id" :size="13" aria-hidden="true" />
              </span>
            </button>
          </div>
        </div>

        <!-- Mobile Bottom Nav (mirrors AppBottomNav.vue on < 768px) -->
        <nav class="al-mobile-nav" :aria-label="isFr ? 'Navigation mobile' : 'Mobile navigation'">
          <button type="button" :class="{ active: activeTab === 'sources' }" @click="activeTab = 'sources'">
            <Compass :size="17" aria-hidden="true" />
            <span>Sources</span>
          </button>
          <button type="button" :class="{ active: activeTab === 'library' }" @click="activeTab = 'library'">
            <Library :size="17" aria-hidden="true" />
            <span>{{ isFr ? 'Biblio' : 'Library' }}</span>
          </button>
          <button type="button" :class="{ active: activeTab === 'downloads' }" @click="activeTab = 'downloads'">
            <Download :size="17" aria-hidden="true" />
            <span>{{ isFr ? 'File' : 'Queue' }}</span>
          </button>
          <button type="button" :class="{ active: activeTab === 'appearance' }" @click="activeTab = 'appearance'">
            <Palette :size="17" aria-hidden="true" />
            <span>{{ isFr ? 'Thème' : 'Theme' }}</span>
          </button>
        </nav>
      </div>
    </section>

    <!-- Bottom 2-column grid: Load inside real AnimeLab + 60-Second Verification Checklist -->
    <section class="al-bottom-grid">
      <div class="al-info-card">
        <div class="al-info-head">
          <Puzzle :size="17" aria-hidden="true" />
          <h3>{{ isFr ? 'Charger ce catalogue dans l’app AnimeLab' : 'Load this catalog inside the AnimeLab app' }}</h3>
        </div>
        <ol class="al-steps">
          <li>{{ isFr ? 'Installez et ouvrez AnimeLab (Desktop, Docker ou Android).' : 'Install and open AnimeLab (Desktop, Docker, or Android).' }}</li>
          <li>{{ isFr ? 'Allez dans Extensions → Seanime.' : 'Open Extensions → Seanime.' }}</li>
          <li>
            {{
              isFr
                ? 'Cliquez sur « Charger la démo libre (CC-BY) » ou collez l’URL du manifeste ci-dessous :'
                : 'Click “Load Open Demo (CC-BY)” or paste either URL below into “Install manifest”:'
            }}
          </li>
        </ol>

        <div class="al-url-list">
          <div class="al-url-item">
            <span class="al-url-lbl">{{ isFr ? 'URL du manifeste direct (recommandé)' : 'Direct Manifest URL (recommended)' }}</span>
            <div class="al-url-box">
              <code>{{ MANIFEST_URL }}</code>
              <button type="button" class="al-copy-btn" @click="copyUrl(MANIFEST_URL, 'manifest')">
                <Check v-if="copiedTarget === 'manifest'" :size="13" aria-hidden="true" />
                <Copy v-else :size="13" aria-hidden="true" />
                {{ copiedTarget === 'manifest' ? (isFr ? 'Copié' : 'Copied') : (isFr ? 'Copier' : 'Copy') }}
              </button>
            </div>
          </div>

          <div class="al-url-item">
            <span class="al-url-lbl">{{ isFr ? 'URL Marketplace Seanime (alternative)' : 'Seanime Marketplace URL (alternative)' }}</span>
            <div class="al-url-box">
              <code>{{ MARKETPLACE_URL }}</code>
              <button type="button" class="al-copy-btn" @click="copyUrl(MARKETPLACE_URL, 'marketplace')">
                <Check v-if="copiedTarget === 'marketplace'" :size="13" aria-hidden="true" />
                <Copy v-else :size="13" aria-hidden="true" />
                {{ copiedTarget === 'marketplace' ? (isFr ? 'Copié' : 'Copied') : (isFr ? 'Copier' : 'Copy') }}
              </button>
            </div>
          </div>
        </div>

        <div class="al-info-actions">
          <a :href="isFr ? '/fr/download' : '/download'" class="al-vp-btn-primary">
            <Download :size="15" aria-hidden="true" />
            {{ isFr ? 'Télécharger AnimeLab v2.0.0' : 'Download AnimeLab v2.0.0' }}
          </a>
          <a :href="MANIFEST_URL" target="_blank" rel="noopener noreferrer" class="al-vp-btn-sec">
            <ExternalLink :size="14" aria-hidden="true" />
            {{ isFr ? 'Voir le JSON brut' : 'Inspect raw JSON' }}
          </a>
        </div>
      </div>

      <div class="al-info-card">
        <div class="al-info-head">
          <ShieldCheck :size="17" aria-hidden="true" />
          <h3>{{ isFr ? 'Scénario de test en 60 secondes' : '60-Second Verification Checklist' }}</h3>
        </div>
        <ol class="al-check-list">
          <li>
            <strong>{{ isFr ? 'Recherche' : 'Search' }} :</strong>
            {{
              isFr
                ? 'tapez Sintel ou demo dans AnimeLab pour parcourir les 4 films Blender libres.'
                : 'type Sintel or demo inside AnimeLab to browse all 4 Creative Commons films.'
            }}
          </li>
          <li>
            <strong>{{ isFr ? 'Lecture & Sous-titres' : 'Stream & Subtitles' }} :</strong>
            {{
              isFr
                ? 'ouvrez Sintel et basculez entre les pistes WebVTT English et Français dans le lecteur intégré.'
                : 'open Sintel and switch between English and Français WebVTT tracks in the built-in player.'
            }}
          </li>
          <li>
            <strong>{{ isFr ? 'Téléchargement MKV multi-piste' : 'Multi-Track MKV Download' }} :</strong>
            {{
              isFr
                ? 'lancez Sintel en sortie MKV softsub et observez le muxing FFmpeg local de la vidéo et des sous-titres.'
                : 'queue Sintel with softsub MKV output and watch FFmpeg mux video + subtitle tracks locally.'
            }}
          </li>
          <li>
            <strong>{{ isFr ? 'Mode avion / hors ligne' : 'Airplane / Offline Mode' }} :</strong>
            {{
              isFr
                ? 'coupez le réseau et relisez l’épisode téléchargé directement depuis votre Bibliothèque.'
                : 'disconnect the network and replay the downloaded file directly from Library.'
            }}
          </li>
        </ol>
      </div>
    </section>
  </div>
</template>

<style scoped>
.al-demo-page {
  margin-top: 0.75rem;
  display: flex;
  flex-direction: column;
  gap: 1.75rem;
}

.al-demo-lead {
  display: flex;
  flex-direction: column;
  gap: 0.75rem;
}

.al-demo-pills {
  display: flex;
  flex-wrap: wrap;
  gap: 0.5rem;
}

.al-lead-pill {
  display: inline-flex;
  align-items: center;
  gap: 0.35rem;
  padding: 0.25rem 0.75rem;
  border-radius: 999px;
  font-size: 0.78rem;
  font-weight: 600;
  color: var(--vp-c-brand-1);
  background: var(--vp-c-brand-soft);
  border: 1px solid rgba(103, 204, 216, 0.25);
}

.al-lead-pill-muted {
  color: var(--vp-c-text-2);
  background: var(--vp-c-bg-soft);
  border-color: var(--al-card-border);
}

.al-lead-desc {
  margin: 0;
  max-width: 82ch;
  color: var(--vp-c-text-2);
  font-size: 0.96rem;
  line-height: 1.6;
}

/* AUTHENTIC ANIMELAB WORKSPACE FRAME */
.al-app-frame {
  display: grid;
  grid-template-columns: 224px minmax(0, 1fr);
  min-height: 580px;
  border-radius: 18px;
  overflow: hidden;
  background: var(--al-bg);
  color: var(--al-text);
  border: 1px solid var(--al-line);
  box-shadow: var(--al-card-shadow);
  transition: grid-template-columns 0.18s ease, background-color 0.2s ease;
}

.al-app-frame.is-collapsed {
  grid-template-columns: 68px minmax(0, 1fr);
}

/* Sidebar */
.al-sidebar {
  background: var(--al-sidebar);
  border-right: 1px solid var(--al-line);
  display: flex;
  flex-direction: column;
  padding: 0.85rem 0.7rem;
  gap: 1rem;
}

.al-sidebar-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.4rem;
  padding: 0.15rem 0.25rem;
}

.al-brand-mark {
  display: inline-flex;
  align-items: center;
  gap: 0.55rem;
  background: transparent;
  border: 0;
  padding: 0;
  cursor: pointer;
  color: var(--al-text);
}

.al-brand-logo {
  width: 28px;
  height: 28px;
  border-radius: 7px;
  object-fit: cover;
  flex-shrink: 0;
}

.al-brand-text {
  font-weight: 800;
  font-size: 1rem;
  letter-spacing: -0.02em;
}

.al-brand-text span {
  color: var(--al-accent);
}

.al-sidebar-nav {
  display: flex;
  flex-direction: column;
  gap: 1rem;
}

.al-nav-group {
  display: flex;
  flex-direction: column;
  gap: 0.2rem;
}

.al-nav-label {
  padding: 0 0.65rem 0.25rem;
  font-size: 0.68rem;
  font-weight: 700;
  letter-spacing: 0.08em;
  text-transform: uppercase;
  color: var(--al-faint);
}

.al-nav-item {
  display: flex;
  align-items: center;
  gap: 0.65rem;
  width: 100%;
  padding: 0.52rem 0.68rem;
  border-radius: 10px;
  border: 0;
  background: transparent;
  color: var(--al-muted);
  font-size: 0.86rem;
  font-weight: 600;
  cursor: pointer;
  text-align: left;
  transition: background-color 0.15s ease, color 0.15s ease;
}

.al-nav-item:hover {
  background: var(--al-panel-strong);
  color: var(--al-text);
}

.al-nav-item.active {
  background: var(--al-accent-soft);
  color: var(--al-accent);
}

.al-nav-count {
  margin-left: auto;
  font-size: 0.72rem;
  color: var(--al-faint);
  font-weight: 700;
}

.al-nav-badge {
  margin-left: auto;
  min-width: 19px;
  height: 19px;
  padding: 0 5px;
  border-radius: 999px;
  background: var(--al-accent);
  color: var(--al-on-accent);
  font-size: 0.7rem;
  font-weight: 800;
  display: inline-flex;
  align-items: center;
  justify-content: center;
}

/* Workspace Main Column */
.al-workspace-main {
  display: flex;
  flex-direction: column;
  min-width: 0;
  position: relative;
}

/* Topbar */
.al-topbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.85rem;
  padding: 0.75rem 1.15rem;
  border-bottom: 1px solid var(--al-line);
  background: var(--al-bg);
}

.al-search-box {
  flex: 1;
  max-width: 460px;
  display: flex;
  align-items: center;
  gap: 0.5rem;
  padding: 0.42rem 0.72rem;
  border-radius: 10px;
  background: var(--al-panel);
  border: 1px solid var(--al-line);
}

.al-search-ico {
  color: var(--al-faint);
  flex-shrink: 0;
}

.al-search-box input {
  flex: 1;
  min-width: 0;
  border: 0;
  background: transparent;
  color: var(--al-text);
  font-size: 0.85rem;
  outline: none;
}

.al-search-box input::placeholder {
  color: var(--al-faint);
}

.al-kbd {
  font-size: 0.68rem;
  font-weight: 700;
  color: var(--al-faint);
  background: var(--al-panel-strong);
  border: 1px solid var(--al-line);
  border-radius: 5px;
  padding: 0.1rem 0.35rem;
  flex-shrink: 0;
}

.al-topbar-right {
  display: flex;
  align-items: center;
  gap: 0.65rem;
}

.al-swatch-row {
  display: inline-flex;
  align-items: center;
  gap: 0.35rem;
  padding: 0.28rem 0.45rem;
  border-radius: 999px;
  background: var(--al-panel);
  border: 1px solid var(--al-line);
}

.al-swatch-dot {
  width: 14px;
  height: 14px;
  border-radius: 999px;
  border: 2px solid transparent;
  cursor: pointer;
  padding: 0;
  transition: transform 0.15s ease;
}

.al-swatch-dot:hover {
  transform: scale(1.15);
}

.al-swatch-dot.active {
  border-color: var(--al-text);
  transform: scale(1.12);
}

.al-topbar-dl-btn {
  display: inline-flex;
  align-items: center;
  gap: 0.4rem;
  padding: 0.42rem 0.72rem;
  border-radius: 10px;
  border: 1px solid var(--al-line);
  background: var(--al-panel);
  color: var(--al-text);
  font-size: 0.8rem;
  font-weight: 600;
  cursor: pointer;
}

.al-topbar-dl-btn.active {
  border-color: var(--al-accent);
  color: var(--al-accent);
  background: var(--al-accent-soft);
}

.al-dl-count {
  padding: 0 5px;
  min-width: 18px;
  height: 18px;
  border-radius: 999px;
  background: var(--al-accent);
  color: var(--al-on-accent);
  font-size: 0.7rem;
  font-weight: 800;
  display: inline-flex;
  align-items: center;
  justify-content: center;
}

.al-workspace-toast {
  position: absolute;
  right: 1rem;
  top: 4.1rem;
  z-index: 25;
  display: inline-flex;
  align-items: center;
  gap: 0.45rem;
  padding: 0.5rem 0.85rem;
  border-radius: 10px;
  background: var(--al-panel-strong);
  border: 1px solid var(--al-accent);
  color: var(--al-text);
  font-size: 0.8rem;
  font-weight: 600;
  box-shadow: 0 10px 26px rgba(0, 0, 0, 0.32);
}

/* Integrated AnimeLab Video Player */
.al-player-modal {
  margin: 1rem 1.15rem 0.25rem;
  border-radius: 14px;
  background: var(--al-panel);
  border: 1px solid var(--al-accent);
  overflow: visible;
  display: flex;
  flex-direction: column;
}

.al-player-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.85rem;
  flex-wrap: wrap;
  padding: 0.85rem 1rem;
  border-bottom: 1px solid var(--al-line);
}

.al-player-title-col {
  display: flex;
  flex-direction: column;
  gap: 0.18rem;
}

.al-player-title-row {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 0.45rem;
}

.al-player-title-row h2 {
  margin: 0 !important;
  border: 0 !important;
  padding: 0 !important;
  font-size: 1.05rem !important;
  font-weight: 800;
  color: var(--al-text);
}

.al-local-badge {
  display: inline-flex;
  align-items: center;
  gap: 0.25rem;
  padding: 0.15rem 0.5rem;
  border-radius: 999px;
  font-size: 0.7rem;
  font-weight: 700;
  background: rgba(16, 185, 129, 0.18);
  color: #34d399;
}

.al-media-pill {
  padding: 0.15rem 0.5rem;
  border-radius: 999px;
  font-size: 0.72rem;
  font-weight: 600;
  background: var(--al-accent-soft);
  color: var(--al-accent);
}

.al-player-sub {
  font-size: 0.78rem;
  color: var(--al-muted);
}

.al-player-header-actions {
  display: flex;
  align-items: center;
  gap: 0.45rem;
}

.al-tracks-wrap {
  position: relative;
}

.al-tracks-sheet {
  position: absolute;
  right: 0;
  top: calc(100% + 8px);
  z-index: 30;
  width: 268px;
  border-radius: 12px;
  background: var(--al-panel-strong);
  border: 1px solid var(--al-line);
  box-shadow: 0 18px 40px rgba(0, 0, 0, 0.42);
  padding: 0.75rem;
  display: flex;
  flex-direction: column;
  gap: 0.75rem;
}

.al-sheet-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-size: 0.8rem;
  font-weight: 700;
  color: var(--al-text);
}

.al-sheet-head span {
  display: inline-flex;
  align-items: center;
  gap: 0.35rem;
}

.al-sheet-section {
  display: flex;
  flex-direction: column;
  gap: 0.35rem;
}

.al-sheet-label {
  display: inline-flex;
  align-items: center;
  gap: 0.3rem;
  font-size: 0.7rem;
  font-weight: 700;
  text-transform: uppercase;
  letter-spacing: 0.06em;
  color: var(--al-faint);
}

.al-sheet-list {
  display: flex;
  flex-direction: column;
  gap: 0.2rem;
}

.al-sheet-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 0.4rem 0.55rem;
  border-radius: 8px;
  border: 0;
  background: transparent;
  color: var(--al-text);
  font-size: 0.8rem;
  font-weight: 500;
  cursor: pointer;
}

.al-sheet-row small {
  color: var(--al-faint);
}

.al-sheet-row:hover {
  background: var(--al-surface);
}

.al-sheet-row.active {
  background: var(--al-accent-soft);
  color: var(--al-accent);
  font-weight: 700;
}

.al-speed-grid {
  display: grid;
  grid-template-columns: repeat(5, 1fr);
  gap: 0.3rem;
}

.al-speed-chip {
  padding: 0.32rem 0.2rem;
  border-radius: 7px;
  border: 1px solid var(--al-line);
  background: var(--al-panel);
  color: var(--al-muted);
  font-size: 0.74rem;
  font-weight: 700;
  cursor: pointer;
}

.al-speed-chip.active {
  background: var(--al-accent);
  color: var(--al-on-accent);
  border-color: var(--al-accent);
}

/* 16:9 Cinema Stage */
.al-player-stage {
  position: relative;
  width: 100%;
  aspect-ratio: 16 / 9;
  max-height: 480px;
  background: #000000;
  display: flex;
  align-items: center;
  justify-content: center;
  overflow: hidden;
}

.al-video-el {
  width: 100%;
  height: 100%;
  display: block;
  object-fit: contain;
  background: #000000;
}

.al-sub-overlay {
  position: absolute;
  left: 50%;
  bottom: 58px;
  transform: translateX(-50%);
  max-width: 88%;
  pointer-events: none;
  text-align: center;
  z-index: 6;
}

.al-sub-overlay span {
  display: inline-block;
  padding: 0.3rem 0.7rem;
  border-radius: 6px;
  background: rgba(0, 0, 0, 0.78);
  color: #ffffff;
  font-size: clamp(0.86rem, 1.5vw, 1.08rem);
  font-weight: 600;
  line-height: 1.38;
  white-space: pre-line;
  text-shadow: 0 1px 2px rgba(0, 0, 0, 0.9);
}

.al-video-loading {
  position: absolute;
  inset: 0;
  background: rgba(0, 0, 0, 0.45);
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 0.6rem;
  color: #ffffff;
  font-size: 0.85rem;
  font-weight: 600;
  pointer-events: none;
}

.al-spinner {
  width: 18px;
  height: 18px;
  border: 2.5px solid rgba(255, 255, 255, 0.3);
  border-top-color: #ffffff;
  border-radius: 999px;
  animation: alSpin 0.8s linear infinite;
}

@keyframes alSpin {
  to {
    transform: rotate(360deg);
  }
}

.al-video-error,
.al-mkv-notice {
  padding: 1.5rem;
  text-align: center;
  max-width: 520px;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 0.85rem;
  color: #e5e7eb;
}

.al-video-error p,
.al-mkv-notice p {
  margin: 0;
  font-size: 0.9rem;
  line-height: 1.5;
}

.al-player-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 0.65rem;
  padding: 0.7rem 1rem;
  border-top: 1px solid var(--al-line);
  background: var(--al-panel-strong);
  border-bottom-left-radius: 13px;
  border-bottom-right-radius: 13px;
}

.al-bar-chips,
.al-bar-right {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 0.4rem;
}

.al-bar-lbl {
  font-size: 0.75rem;
  font-weight: 700;
  color: var(--al-faint);
}

.al-bar-link {
  display: inline-flex;
  align-items: center;
  gap: 0.3rem;
  padding: 0.28rem 0.6rem;
  border-radius: 7px;
  border: 1px solid var(--al-line);
  color: var(--al-text) !important;
  text-decoration: none !important;
  font-size: 0.76rem;
  font-weight: 600;
}

.al-bar-link:hover {
  border-color: var(--al-accent);
  color: var(--al-accent) !important;
}

/* Views */
.al-view-body {
  padding: 1.15rem;
  display: flex;
  flex-direction: column;
  gap: 1rem;
  flex: 1;
}

.al-view-head {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 0.75rem;
}

.al-source-kicker {
  display: inline-flex;
  align-items: center;
  gap: 0.3rem;
  font-size: 0.72rem;
  font-weight: 700;
  text-transform: uppercase;
  letter-spacing: 0.06em;
  color: var(--al-accent);
  margin-bottom: 0.15rem;
}

.al-view-head h3 {
  margin: 0 !important;
  font-size: 1.15rem !important;
  font-weight: 800;
  color: var(--al-text);
}

.al-view-sub {
  margin: 0.2rem 0 0;
  font-size: 0.84rem;
  color: var(--al-muted);
}

.al-filter-row,
.al-dl-head-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 0.4rem;
}

.al-chip {
  padding: 0.3rem 0.68rem;
  border-radius: 999px;
  border: 1px solid var(--al-line);
  background: var(--al-panel);
  color: var(--al-muted);
  font-size: 0.76rem;
  font-weight: 600;
  cursor: pointer;
  transition: all 0.15s ease;
}

.al-chip:hover {
  border-color: var(--al-accent);
  color: var(--al-text);
}

.al-chip.active {
  background: var(--al-accent);
  color: var(--al-on-accent);
  border-color: var(--al-accent);
}

/* PosterCard Grid (mirrors frontend/src/components/PosterCard.vue) */
.al-poster-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 0.9rem;
}

.al-poster-card {
  display: flex;
  flex-direction: column;
  border-radius: 13px;
  overflow: hidden;
  background: var(--al-panel);
  border: 1px solid var(--al-line);
  transition: transform 0.16s ease, border-color 0.16s ease, box-shadow 0.16s ease;
}

.al-poster-card:hover {
  transform: translateY(-2px);
  border-color: var(--al-accent);
  box-shadow: 0 12px 24px rgba(0, 0, 0, 0.2);
}

.al-poster-card.is-playing {
  border-color: var(--al-accent);
  box-shadow: 0 0 0 2px var(--al-accent-soft);
}

.al-poster-media {
  position: relative;
  height: 152px;
  padding: 0.65rem;
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  cursor: pointer;
  overflow: hidden;
}

.al-poster-orb {
  position: absolute;
  width: 118px;
  height: 118px;
  border-radius: 999px;
  right: -20px;
  top: -16px;
  opacity: 0.28;
  filter: blur(18px);
  pointer-events: none;
}

.al-poster-top-row {
  position: relative;
  z-index: 2;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.35rem;
}

.al-poster-pill,
.al-poster-local,
.al-poster-lib,
.al-autodl-pill {
  display: inline-flex;
  align-items: center;
  gap: 0.25rem;
  padding: 0.15rem 0.48rem;
  border-radius: 6px;
  font-size: 0.68rem;
  font-weight: 700;
  background: rgba(0, 0, 0, 0.56);
  color: #ffffff;
  backdrop-filter: blur(4px);
}

.al-poster-local {
  background: rgba(16, 185, 129, 0.85);
  color: #032217;
}

.al-poster-lib {
  background: rgba(255, 255, 255, 0.18);
}

.al-autodl-pill {
  border: 0;
  cursor: pointer;
}

.al-autodl-pill.on {
  background: var(--al-accent);
  color: var(--al-on-accent);
}

.al-play-circle {
  position: absolute;
  left: 50%;
  top: 50%;
  transform: translate(-50%, -50%);
  z-index: 2;
  width: 44px;
  height: 44px;
  border-radius: 999px;
  display: flex;
  align-items: center;
  justify-content: center;
  background: rgba(0, 0, 0, 0.55);
  border: 1.5px solid rgba(255, 255, 255, 0.72);
  color: #ffffff;
  transition: transform 0.16s ease, background-color 0.16s ease, border-color 0.16s ease;
}

.al-poster-card:hover .al-play-circle,
.al-play-circle.active {
  transform: translate(-50%, -50%) scale(1.08);
  background: var(--al-accent);
  border-color: var(--al-accent);
  color: var(--al-on-accent);
}

.al-poster-scrim {
  position: relative;
  z-index: 2;
  display: flex;
  flex-wrap: wrap;
  gap: 0.3rem;
}

.al-scrim-chip {
  padding: 0.12rem 0.42rem;
  border-radius: 5px;
  font-size: 0.68rem;
  font-weight: 700;
  background: rgba(0, 0, 0, 0.62);
  color: #f3f4f6;
}

.al-scrim-accent {
  background: var(--al-accent);
  color: var(--al-on-accent);
}

.al-poster-body {
  padding: 0.75rem 0.8rem 0.65rem;
  display: flex;
  flex-direction: column;
  gap: 0.35rem;
  flex: 1;
  cursor: pointer;
}

.al-poster-title-row {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 0.4rem;
}

.al-poster-body h4 {
  margin: 0 !important;
  font-size: 0.94rem !important;
  font-weight: 800;
  color: var(--al-text);
}

.al-poster-year {
  font-size: 0.72rem;
  color: var(--al-faint);
  font-weight: 600;
}

.al-poster-desc {
  margin: 0;
  font-size: 0.78rem;
  line-height: 1.45;
  color: var(--al-muted);
}

.al-poster-footer {
  padding: 0 0.8rem 0.8rem;
  display: flex;
  align-items: center;
  gap: 0.4rem;
}

/* Reusable buttons inside workspace */
.al-btn-accent,
.al-btn-accent-sm {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 0.35rem;
  padding: 0.46rem 0.82rem;
  border-radius: 9px;
  border: 0;
  background: var(--al-accent);
  color: var(--al-on-accent) !important;
  font-size: 0.8rem;
  font-weight: 700;
  cursor: pointer;
  text-decoration: none !important;
  transition: background-color 0.15s ease;
}

.al-btn-accent:hover,
.al-btn-accent-sm:hover {
  background: var(--al-accent-2);
}

.al-btn-accent-sm {
  padding: 0.34rem 0.65rem;
  font-size: 0.76rem;
}

.al-btn-grow {
  flex: 1;
}

.al-btn-sec {
  display: inline-flex;
  align-items: center;
  gap: 0.38rem;
  padding: 0.44rem 0.74rem;
  border-radius: 9px;
  border: 1px solid var(--al-line);
  background: var(--al-panel-strong);
  color: var(--al-text);
  font-size: 0.79rem;
  font-weight: 600;
  cursor: pointer;
}

.al-btn-sec:hover,
.al-btn-sec.active {
  border-color: var(--al-accent);
  color: var(--al-accent);
}

.al-icon-btn,
.al-icon-btn-sm,
.al-icon-action {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 32px;
  height: 32px;
  border-radius: 8px;
  border: 1px solid var(--al-line);
  background: var(--al-panel-strong);
  color: var(--al-muted);
  cursor: pointer;
  flex-shrink: 0;
}

.al-icon-btn-sm {
  width: 26px;
  height: 26px;
}

.al-icon-btn:hover,
.al-icon-btn-sm:hover,
.al-icon-action:hover,
.al-icon-action.active {
  border-color: var(--al-accent);
  color: var(--al-accent);
}

/* Downloads, History, Extensions, Appearance views */
.al-dl-stats {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 0.75rem;
}

.al-stat-box {
  padding: 0.75rem 0.9rem;
  border-radius: 11px;
  background: var(--al-panel);
  border: 1px solid var(--al-line);
  display: flex;
  flex-direction: column;
  gap: 0.2rem;
}

.al-stat-box span {
  font-size: 0.74rem;
  color: var(--al-faint);
  font-weight: 600;
}

.al-stat-box strong {
  font-size: 1.15rem;
  color: var(--al-text);
}

.al-empty-box {
  padding: 2.2rem 1rem;
  border-radius: 12px;
  border: 1px dashed var(--al-line);
  background: var(--al-panel);
  color: var(--al-muted);
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 0.6rem;
  text-align: center;
}

.al-empty-box p {
  margin: 0;
  font-size: 0.86rem;
  max-width: 46ch;
}

.al-task-list {
  display: flex;
  flex-direction: column;
  gap: 0.65rem;
}

.al-task-card,
.al-ext-card {
  padding: 0.85rem 0.95rem;
  border-radius: 12px;
  background: var(--al-panel);
  border: 1px solid var(--al-line);
  display: flex;
  flex-direction: column;
  gap: 0.55rem;
}

.al-task-top,
.al-task-bottom {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 0.5rem;
}

.al-task-meta {
  display: block;
  font-size: 0.78rem;
  color: var(--al-muted);
  margin: 0.1rem 0 0;
}

.al-status-pill {
  padding: 0.16rem 0.55rem;
  border-radius: 999px;
  font-size: 0.71rem;
  font-weight: 700;
  background: var(--al-accent-soft);
  color: var(--al-accent);
}

.al-status-pill.st-completed {
  background: rgba(16, 185, 129, 0.18);
  color: #34d399;
}

.al-status-pill.st-paused {
  background: rgba(245, 158, 11, 0.18);
  color: #fbbf24;
}

.al-progress-track {
  height: 7px;
  border-radius: 999px;
  background: var(--al-surface);
  overflow: hidden;
}

.al-progress-fill {
  height: 100%;
  border-radius: 999px;
  background: var(--al-accent);
  transition: width 0.35s ease;
}

.al-task-bottom {
  font-size: 0.76rem;
  color: var(--al-muted);
}

.al-task-btns {
  display: flex;
  align-items: center;
  gap: 0.35rem;
}

.al-ext-card {
  flex-direction: row;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 0.85rem;
}

.al-ext-main {
  display: flex;
  align-items: center;
  gap: 0.75rem;
}

.al-ext-icon {
  width: 40px;
  height: 40px;
  border-radius: 10px;
  object-fit: cover;
}

.al-ext-title-row {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 0.45rem;
}

.al-ext-actions {
  display: flex;
  align-items: center;
  gap: 0.45rem;
}

/* Palette Picker (mirrors ThemePicker.vue) */
.al-palette-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(140px, 1fr));
  gap: 0.75rem;
}

.al-palette-card {
  display: flex;
  flex-direction: column;
  gap: 0.45rem;
  padding: 0.55rem;
  border-radius: 12px;
  border: 1.5px solid var(--al-line);
  background: var(--al-panel);
  color: var(--al-text);
  cursor: pointer;
  text-align: left;
}

.al-palette-card.active {
  border-color: var(--al-accent);
  background: var(--al-accent-soft);
}

.al-palette-mini {
  height: 62px;
  border-radius: 8px;
  border: 1px solid;
  display: grid;
  grid-template-columns: 22px 1fr;
  overflow: hidden;
}

.al-mini-content {
  padding: 7px;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.al-mini-bar {
  height: 7px;
  width: 56%;
  border-radius: 99px;
}

.al-mini-cards {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 5px;
  flex: 1;
}

.al-mini-cards i {
  display: block;
  border-radius: 4px;
}

.al-palette-name {
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-size: 0.8rem;
  font-weight: 700;
}

.al-mobile-nav {
  display: none;
}

/* Bottom 2-column info grid (VitePress native colors) */
.al-bottom-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 1.15rem;
}

.al-info-card {
  padding: 1.3rem 1.4rem;
  border-radius: 14px;
  background: var(--vp-c-bg-soft);
  border: 1px solid var(--al-card-border);
  display: flex;
  flex-direction: column;
  gap: 0.9rem;
  min-width: 0;
  overflow: hidden;
}

.al-info-head {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  color: var(--vp-c-brand-1);
}

.al-info-head h3 {
  margin: 0 !important;
  font-size: 1.05rem !important;
  color: var(--vp-c-text-1);
}

.al-steps,
.al-check-list {
  margin: 0 !important;
  padding-left: 1.2rem !important;
  display: flex;
  flex-direction: column;
  gap: 0.5rem;
  color: var(--vp-c-text-2);
  font-size: 0.9rem;
  line-height: 1.55;
}

.al-check-list strong {
  color: var(--vp-c-text-1);
}

.al-url-list {
  display: flex;
  flex-direction: column;
  gap: 0.65rem;
}

.al-url-item {
  display: flex;
  flex-direction: column;
  gap: 0.3rem;
  min-width: 0;
}

.al-url-lbl {
  font-size: 0.76rem;
  font-weight: 600;
  color: var(--vp-c-text-2);
}

.al-url-box {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.5rem;
  padding: 0.45rem 0.55rem 0.45rem 0.75rem;
  border-radius: 9px;
  background: var(--vp-c-bg);
  border: 1px solid var(--al-card-border);
  min-width: 0;
  max-width: 100%;
  overflow: hidden;
}

.al-url-box code {
  flex: 1;
  display: block;
  font-size: 0.79rem;
  color: var(--vp-c-text-1);
  background: transparent !important;
  padding: 0 !important;
  white-space: nowrap;
  overflow-x: auto;
  min-width: 0;
}

.al-copy-btn {
  display: inline-flex;
  align-items: center;
  gap: 0.3rem;
  padding: 0.34rem 0.65rem;
  border-radius: 7px;
  border: 1px solid var(--al-card-border);
  background: var(--vp-c-bg-soft);
  color: var(--vp-c-text-1);
  font-size: 0.77rem;
  font-weight: 600;
  cursor: pointer;
  flex-shrink: 0;
}

.al-copy-btn:hover {
  border-color: var(--vp-c-brand-1);
  color: var(--vp-c-brand-1);
}

.al-info-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 0.6rem;
  margin-top: auto;
}

.al-vp-btn-primary,
.al-vp-btn-sec {
  display: inline-flex;
  align-items: center;
  gap: 0.4rem;
  padding: 0.54rem 0.95rem;
  border-radius: 9px;
  font-size: 0.85rem;
  font-weight: 700;
  text-decoration: none !important;
}

.al-vp-btn-primary {
  background: var(--vp-c-brand-1);
  color: #ffffff !important;
}

.dark .al-vp-btn-primary {
  color: #091416 !important;
}

.al-vp-btn-sec {
  background: var(--vp-c-bg);
  border: 1px solid var(--al-card-border);
  color: var(--vp-c-text-1) !important;
}

.al-vp-btn-sec:hover {
  border-color: var(--vp-c-brand-1);
}

/* Responsive Breakpoints */
@media (max-width: 1100px) {
  .al-poster-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

@media (max-width: 860px) {
  .al-bottom-grid {
    grid-template-columns: 1fr;
  }
}

@media (max-width: 760px) {
  .al-app-frame,
  .al-app-frame.is-collapsed {
    grid-template-columns: 1fr;
  }

  .al-sidebar {
    display: none;
  }

  .al-mobile-nav {
    display: grid;
    grid-template-columns: repeat(4, 1fr);
    border-top: 1px solid var(--al-line);
    background: var(--al-sidebar);
    padding: 0.35rem 0.25rem;
  }

  .al-mobile-nav button {
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: 0.18rem;
    padding: 0.38rem 0.2rem;
    border: 0;
    background: transparent;
    color: var(--al-muted);
    font-size: 0.7rem;
    font-weight: 700;
    cursor: pointer;
  }

  .al-mobile-nav button.active {
    color: var(--al-accent);
  }

  .al-kbd,
  .al-hide-xs,
  .al-swatch-row {
    display: none;
  }

  .al-poster-grid {
    grid-template-columns: 1fr;
  }

  .al-dl-stats {
    grid-template-columns: 1fr;
  }
}
</style>
