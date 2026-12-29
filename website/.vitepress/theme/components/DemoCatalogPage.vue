<script setup lang="ts">
import { computed, nextTick, ref } from 'vue'
import {
  Check,
  Copy,
  Download,
  ExternalLink,
  Film,
  Play,
  ShieldCheck,
  Subtitles,
  X,
} from 'lucide-vue-next'

const props = withDefaults(
  defineProps<{
    lang?: 'en' | 'fr'
  }>(),
  { lang: 'en' },
)

const isFr = computed(() => props.lang === 'fr')

const MANIFEST_URL = 'https://getanimelab.pages.dev/demo/open-animation.json'
const MARKETPLACE_URL = 'https://getanimelab.pages.dev/demo/marketplace.json'

interface FilmSource {
  label: string
  url: string
  mime: string
  browserPlayable: boolean
}

interface FilmSubtitle {
  srclang: string
  label: string
  src: string
}

interface DemoFilm {
  id: string
  title: string
  studio: string
  license: string
  accent: string
  gradient: string
  formats: string
  subtitlesSummary: string
  desc: string
  projectUrl: string
  sources: FilmSource[]
  subtitles: FilmSubtitle[]
}

const films = computed<DemoFilm[]>(() =>
  isFr.value
    ? [
        {
          id: 'sintel',
          title: 'Sintel',
          studio: 'Blender Foundation',
          license: 'CC-BY 3.0',
          accent: '#fb923c',
          gradient: 'linear-gradient(135deg, #3b1320 0%, #7c2434 55%, #160e16 100%)',
          formats: 'MP4 (1080p / 720p / 480p) & MKV HD',
          subtitlesSummary: 'Sous-titres WebVTT EN + FR',
          desc: 'Idéal pour tester la sélection de résolution, les sous-titres multi-langues, le muxing FFmpeg en MKV et la lecture hors-ligne.',
          projectUrl: 'https://durian.blender.org/',
          sources: [
            {
              label: 'MP4 720p',
              url: 'https://download.blender.org/durian/trailer/sintel_trailer-720p.mp4',
              mime: 'video/mp4',
              browserPlayable: true,
            },
            {
              label: 'MP4 1080p',
              url: 'https://download.blender.org/durian/trailer/sintel_trailer-1080p.mp4',
              mime: 'video/mp4',
              browserPlayable: true,
            },
            {
              label: 'MP4 480p',
              url: 'https://download.blender.org/durian/trailer/sintel_trailer-480p.mp4',
              mime: 'video/mp4',
              browserPlayable: true,
            },
            {
              label: 'MKV 1080p (fichier)',
              url: 'https://download.blender.org/durian/trailer/Sintel_Trailer.1080p.DivX_Plus_HD.mkv',
              mime: 'video/x-matroska',
              browserPlayable: false,
            },
          ],
          subtitles: [
            { srclang: 'fr', label: 'Français', src: '/demo/subtitles/sintel-fr.vtt' },
            { srclang: 'en', label: 'English', src: '/demo/subtitles/sintel-en.vtt' },
          ],
        },
        {
          id: 'big-buck-bunny',
          title: 'Big Buck Bunny',
          studio: 'Blender Foundation',
          license: 'CC-BY 3.0',
          accent: '#4ade80',
          gradient: 'linear-gradient(135deg, #0f2c24 0%, #1d6b56 55%, #0c1718 100%)',
          formats: '1080p / 720p / 480p HD',
          subtitlesSummary: 'Sous-titres WebVTT EN + FR',
          desc: 'Court-métrage rapide à télécharger pour vérifier la file de téléchargement, la pause/reprise et les pistes sous-titres.',
          projectUrl: 'https://peach.blender.org/',
          sources: [
            {
              label: 'HD 720p',
              url: 'https://download.blender.org/peach/trailer/trailer_720p.mov',
              mime: 'video/mp4',
              browserPlayable: true,
            },
            {
              label: 'HD 1080p',
              url: 'https://download.blender.org/peach/trailer/trailer_1080p.mov',
              mime: 'video/mp4',
              browserPlayable: true,
            },
            {
              label: 'SD 480p',
              url: 'https://download.blender.org/peach/trailer/trailer_480p.mov',
              mime: 'video/mp4',
              browserPlayable: true,
            },
          ],
          subtitles: [
            { srclang: 'fr', label: 'Français', src: '/demo/subtitles/bbb-fr.vtt' },
            { srclang: 'en', label: 'English', src: '/demo/subtitles/bbb-en.vtt' },
          ],
        },
        {
          id: 'elephants-dream',
          title: 'Elephants Dream',
          studio: 'Blender Foundation',
          license: 'CC-BY 2.5',
          accent: '#a78bfa',
          gradient: 'linear-gradient(135deg, #1b1738 0%, #43327d 55%, #0f111c 100%)',
          formats: 'Film complet 720p / 480p',
          subtitlesSummary: 'Flux direct H.264 / AAC',
          desc: 'Premier film ouvert de la Blender Foundation, idéal pour tester un téléchargement complet et la reprise de position.',
          projectUrl: 'https://orange.blender.org/',
          sources: [
            {
              label: 'Film complet 720p',
              url: 'https://download.blender.org/ED/elephantsdream-720-h264-st-aac.mov',
              mime: 'video/mp4',
              browserPlayable: true,
            },
            {
              label: 'Film complet 480p',
              url: 'https://download.blender.org/ED/elephantsdream-480-h264-st-aac.mov',
              mime: 'video/mp4',
              browserPlayable: true,
            },
          ],
          subtitles: [],
        },
        {
          id: 'tears-of-steel',
          title: 'Tears of Steel',
          studio: 'Blender Foundation',
          license: 'CC-BY 3.0',
          accent: '#67ccd8',
          gradient: 'linear-gradient(135deg, #0d2230 0%, #195570 55%, #0a141a 100%)',
          formats: 'Film complet 720p HD',
          subtitlesSummary: 'Flux direct H.264 / AAC',
          desc: 'Court-métrage de science-fiction libre pour tester le lecteur intégré et le transfert vers mpv ou VLC.',
          projectUrl: 'https://mango.blender.org/',
          sources: [
            {
              label: 'Film complet 720p',
              url: 'https://download.blender.org/demo/movies/ToS/tears_of_steel_720p.mov',
              mime: 'video/mp4',
              browserPlayable: true,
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
          accent: '#fb923c',
          gradient: 'linear-gradient(135deg, #3b1320 0%, #7c2434 55%, #160e16 100%)',
          formats: 'MP4 (1080p / 720p / 480p) & HD MKV',
          subtitlesSummary: 'EN + FR WebVTT subtitles',
          desc: 'Best sample for testing resolution switching, multi-language subtitles, FFmpeg MKV muxing, and offline playback.',
          projectUrl: 'https://durian.blender.org/',
          sources: [
            {
              label: 'MP4 720p',
              url: 'https://download.blender.org/durian/trailer/sintel_trailer-720p.mp4',
              mime: 'video/mp4',
              browserPlayable: true,
            },
            {
              label: 'MP4 1080p',
              url: 'https://download.blender.org/durian/trailer/sintel_trailer-1080p.mp4',
              mime: 'video/mp4',
              browserPlayable: true,
            },
            {
              label: 'MP4 480p',
              url: 'https://download.blender.org/durian/trailer/sintel_trailer-480p.mp4',
              mime: 'video/mp4',
              browserPlayable: true,
            },
            {
              label: 'MKV 1080p (file)',
              url: 'https://download.blender.org/durian/trailer/Sintel_Trailer.1080p.DivX_Plus_HD.mkv',
              mime: 'video/x-matroska',
              browserPlayable: false,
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
          accent: '#4ade80',
          gradient: 'linear-gradient(135deg, #0f2c24 0%, #1d6b56 55%, #0c1718 100%)',
          formats: '1080p / 720p / 480p HD',
          subtitlesSummary: 'EN + FR WebVTT subtitles',
          desc: 'Lightweight animated short ideal for quick queue, pause/resume, and subtitle track checks.',
          projectUrl: 'https://peach.blender.org/',
          sources: [
            {
              label: 'HD 720p',
              url: 'https://download.blender.org/peach/trailer/trailer_720p.mov',
              mime: 'video/mp4',
              browserPlayable: true,
            },
            {
              label: 'HD 1080p',
              url: 'https://download.blender.org/peach/trailer/trailer_1080p.mov',
              mime: 'video/mp4',
              browserPlayable: true,
            },
            {
              label: 'SD 480p',
              url: 'https://download.blender.org/peach/trailer/trailer_480p.mov',
              mime: 'video/mp4',
              browserPlayable: true,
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
          accent: '#a78bfa',
          gradient: 'linear-gradient(135deg, #1b1738 0%, #43327d 55%, #0f111c 100%)',
          formats: 'Full short film 720p / 480p',
          subtitlesSummary: 'Direct H.264 / AAC stream',
          desc: 'The Blender Foundation’s first open movie — great for testing full-length downloads and resume position.',
          projectUrl: 'https://orange.blender.org/',
          sources: [
            {
              label: 'Full Film 720p',
              url: 'https://download.blender.org/ED/elephantsdream-720-h264-st-aac.mov',
              mime: 'video/mp4',
              browserPlayable: true,
            },
            {
              label: 'Full Film 480p',
              url: 'https://download.blender.org/ED/elephantsdream-480-h264-st-aac.mov',
              mime: 'video/mp4',
              browserPlayable: true,
            },
          ],
          subtitles: [],
        },
        {
          id: 'tears-of-steel',
          title: 'Tears of Steel',
          studio: 'Blender Foundation',
          license: 'CC-BY 3.0',
          accent: '#67ccd8',
          gradient: 'linear-gradient(135deg, #0d2230 0%, #195570 55%, #0a141a 100%)',
          formats: 'Full short film 720p HD',
          subtitlesSummary: 'Direct H.264 / AAC stream',
          desc: 'Creative Commons sci-fi short film to test the built-in player and external player handoff (mpv / VLC).',
          projectUrl: 'https://mango.blender.org/',
          sources: [
            {
              label: 'Full Film 720p',
              url: 'https://download.blender.org/demo/movies/ToS/tears_of_steel_720p.mov',
              mime: 'video/mp4',
              browserPlayable: true,
            },
          ],
          subtitles: [],
        },
      ],
)

const activeFilmId = ref<string | null>(null)
const activeSourceIndex = ref(0)
const copiedTarget = ref<'manifest' | 'marketplace' | null>(null)
const playerStageRef = ref<HTMLElement | null>(null)

const activeFilm = computed(() => films.value.find((f) => f.id === activeFilmId.value) ?? null)
const activeSource = computed(() => {
  const film = activeFilm.value
  if (!film) return null
  return film.sources[activeSourceIndex.value] ?? film.sources[0]
})

async function selectFilm(film: DemoFilm) {
  activeFilmId.value = film.id
  activeSourceIndex.value = 0
  await nextTick()
  playerStageRef.value?.scrollIntoView({ behavior: 'smooth', block: 'nearest' })
}

function selectSource(idx: number) {
  activeSourceIndex.value = idx
}

function closePlayer() {
  activeFilmId.value = null
}

async function copyUrl(url: string, target: 'manifest' | 'marketplace') {
  try {
    await navigator.clipboard.writeText(url)
    copiedTarget.value = target
    setTimeout(() => {
      copiedTarget.value = null
    }, 2200)
  } catch {
    /* Clipboard unavailable */
  }
}
</script>

<template>
  <div class="al-demo-shell">
    <!-- Top interactive intro header -->
    <section class="al-demo-intro">
      <div class="al-demo-badges">
        <span class="al-demo-pill">
          <ShieldCheck :size="14" aria-hidden="true" />
          {{ isFr ? '100 % libre de droits · Creative Commons CC-BY' : '100% Legal & Open · Creative Commons CC-BY' }}
        </span>
        <span class="al-demo-pill al-demo-pill-muted">
          {{ isFr ? 'Desktop · Docker · Android (Core / Standard / Complète)' : 'Desktop · Docker · Android (Core / Standard / Full)' }}
        </span>
      </div>

      <p class="al-demo-subtitle">
        {{
          isFr
            ? 'Cliquez sur n’importe quel film ci-dessous pour le lire directement dans le navigateur avec ses pistes de sous-titres EN/FR, télécharger le fichier vidéo ou charger le catalogue complet dans AnimeLab.'
            : 'Click any film below to stream it right in your browser with EN/FR subtitles, download the source file, or load the full catalog inside AnimeLab.'
        }}
      </p>
    </section>

    <!-- Live Interactive Player Drawer (appears when any card is clicked) -->
    <section
      v-if="activeFilm && activeSource"
      ref="playerStageRef"
      class="al-player-panel"
      data-testid="demo-active-player"
    >
      <div class="al-player-header">
        <div>
          <span class="al-player-kicker">{{ activeFilm.license }} · {{ activeFilm.studio }}</span>
          <h2>{{ activeFilm.title }} — {{ activeSource.label }}</h2>
        </div>
        <button
          type="button"
          class="al-close-btn"
          :aria-label="isFr ? 'Fermer le lecteur' : 'Close player'"
          @click="closePlayer"
        >
          <X :size="18" aria-hidden="true" />
          <span>{{ isFr ? 'Fermer' : 'Close' }}</span>
        </button>
      </div>

      <div class="al-player-media">
        <video
          v-if="activeSource.browserPlayable"
          :key="`${activeFilm.id}-${activeSource.url}`"
          controls
          autoplay
          preload="metadata"
          crossorigin="anonymous"
          class="al-video-el"
        >
          <source :src="activeSource.url" :type="activeSource.mime" />
          <track
            v-for="(sub, idx) in activeFilm.subtitles"
            :key="sub.srclang"
            kind="subtitles"
            :src="sub.src"
            :srclang="sub.srclang"
            :label="sub.label"
            :default="idx === 0"
          />
        </video>
        <div v-else class="al-mkv-notice">
          <Film :size="28" aria-hidden="true" />
          <p>
            {{
              isFr
                ? 'Les navigateurs web ne décodent pas nativement le conteneur MKV : téléchargez ce fichier ou ouvrez-le directement dans le lecteur MKV intégré d’AnimeLab.'
                : 'Web browsers do not natively play MKV containers: download this file directly or open it inside AnimeLab’s built-in multi-track MKV player.'
            }}
          </p>
          <a :href="activeSource.url" target="_blank" rel="noopener noreferrer" class="al-btn al-btn-primary">
            <Download :size="15" aria-hidden="true" />
            {{ isFr ? 'Télécharger le fichier MKV' : 'Download MKV file' }}
          </a>
        </div>
      </div>

      <div class="al-player-controls-bar">
        <div class="al-quality-group">
          <span class="al-bar-label">{{ isFr ? 'Qualité / Format :' : 'Quality / Format:' }}</span>
          <button
            v-for="(src, idx) in activeFilm.sources"
            :key="src.url"
            type="button"
            class="al-chip-btn"
            :class="{ active: idx === activeSourceIndex }"
            @click="selectSource(idx)"
          >
            {{ src.label }}
          </button>
        </div>

        <div class="al-player-actions">
          <a
            :href="activeSource.url"
            target="_blank"
            rel="noopener noreferrer"
            class="al-btn al-btn-secondary"
          >
            <Download :size="15" aria-hidden="true" />
            {{ isFr ? 'Télécharger la vidéo' : 'Download video' }}
          </a>
          <a
            :href="activeFilm.projectUrl"
            target="_blank"
            rel="noopener noreferrer"
            class="al-btn al-btn-ghost"
          >
            {{ isFr ? 'Page Blender officielle' : 'Official Blender page' }}
            <ExternalLink :size="14" aria-hidden="true" />
          </a>
        </div>
      </div>
    </section>

    <!-- Clickable 4-Film Grid -->
    <section class="al-catalog-section">
      <div class="al-section-row">
        <h2>{{ isFr ? 'Films ouverts inclus — cliquez pour lire' : 'Included Open Films — click to play' }}</h2>
        <span class="al-section-hint">
          {{ isFr ? '4 films Creative Commons · Flux officiels download.blender.org' : '4 Creative Commons films · Official download.blender.org streams' }}
        </span>
      </div>

      <div class="al-films-grid">
        <article
          v-for="film in films"
          :key="film.id"
          class="al-film-card"
          :class="{ selected: activeFilmId === film.id }"
          role="button"
          tabindex="0"
          :data-testid="`demo-film-card-${film.id}`"
          @click="selectFilm(film)"
          @keydown.enter.prevent="selectFilm(film)"
          @keydown.space.prevent="selectFilm(film)"
        >
          <div class="al-film-artwork" :style="{ background: film.gradient }">
            <div class="al-art-orb" :style="{ background: film.accent }"></div>
            <div class="al-art-ring" :style="{ borderColor: film.accent }"></div>
            <div class="al-art-top">
              <span class="al-art-license">{{ film.license }}</span>
              <span v-if="film.subtitles.length" class="al-art-sub-badge">EN · FR</span>
            </div>
            <div class="al-art-play">
              <Play :size="22" aria-hidden="true" />
            </div>
            <div class="al-art-bottom">
              <span class="al-art-studio">{{ film.studio }}</span>
              <strong class="al-art-title">{{ film.title }}</strong>
            </div>
          </div>

          <div class="al-film-body">
            <p class="al-film-desc">{{ film.desc }}</p>
            <div class="al-film-meta">
              <span><Film :size="14" aria-hidden="true" /> {{ film.formats }}</span>
              <span><Subtitles :size="14" aria-hidden="true" /> {{ film.subtitlesSummary }}</span>
            </div>
            <div class="al-film-footer" @click.stop>
              <button
                type="button"
                class="al-card-play-btn"
                :data-testid="`demo-play-btn-${film.id}`"
                @click="selectFilm(film)"
              >
                <Play :size="14" aria-hidden="true" />
                {{
                  activeFilmId === film.id
                    ? isFr
                      ? 'En lecture'
                      : 'Now playing'
                    : isFr
                      ? 'Regarder'
                      : 'Watch now'
                }}
              </button>
              <a
                :href="film.sources[0].url"
                target="_blank"
                rel="noopener noreferrer"
                class="al-card-dl-link"
                :title="isFr ? 'Téléchargement direct' : 'Direct download'"
              >
                <Download :size="14" aria-hidden="true" />
                {{ isFr ? 'Fichier' : 'File' }}
              </a>
            </div>
          </div>
        </article>
      </div>
    </section>

    <!-- Two-column Bottom Section: Load inside AnimeLab + 60-second checklist -->
    <section class="al-import-grid">
      <div class="al-info-card">
        <h2>
          {{
            isFr
              ? 'Importer ce catalogue dans AnimeLab'
              : 'Load this catalog inside AnimeLab'
          }}
        </h2>
        <p class="al-info-lead">
          {{
            isFr
              ? 'Ouvrez AnimeLab → Extensions → Seanime, puis cliquez sur « Charger la démo libre » ou collez l’une des URLs ci-dessous :'
              : 'Open AnimeLab → Extensions → Seanime, then click “Load Open Demo” or paste either URL below:'
          }}
        </p>

        <div class="al-url-stack">
          <div class="al-url-item">
            <span class="al-url-label">
              {{ isFr ? 'Manifeste direct (recommandé)' : 'Direct Manifest URL (recommended)' }}
            </span>
            <div class="al-url-box">
              <code>{{ MANIFEST_URL }}</code>
              <button type="button" class="al-copy-btn" @click="copyUrl(MANIFEST_URL, 'manifest')">
                <Check v-if="copiedTarget === 'manifest'" :size="15" aria-hidden="true" />
                <Copy v-else :size="15" aria-hidden="true" />
                <span>{{ copiedTarget === 'manifest' ? (isFr ? 'Copié' : 'Copied') : (isFr ? 'Copier' : 'Copy') }}</span>
              </button>
            </div>
          </div>

          <div class="al-url-item">
            <span class="al-url-label">
              {{ isFr ? 'Marketplace Seanime (alternative)' : 'Seanime Marketplace URL (alternative)' }}
            </span>
            <div class="al-url-box">
              <code>{{ MARKETPLACE_URL }}</code>
              <button type="button" class="al-copy-btn" @click="copyUrl(MARKETPLACE_URL, 'marketplace')">
                <Check v-if="copiedTarget === 'marketplace'" :size="15" aria-hidden="true" />
                <Copy v-else :size="15" aria-hidden="true" />
                <span>{{ copiedTarget === 'marketplace' ? (isFr ? 'Copié' : 'Copied') : (isFr ? 'Copier' : 'Copy') }}</span>
              </button>
            </div>
          </div>
        </div>

        <div class="al-info-actions">
          <a :href="isFr ? '/fr/download' : '/download'" class="al-btn al-btn-primary">
            <Download :size="15" aria-hidden="true" />
            {{ isFr ? 'Télécharger AnimeLab v2.0.0' : 'Download AnimeLab v2.0.0' }}
          </a>
          <a
            :href="MANIFEST_URL"
            target="_blank"
            rel="noopener noreferrer"
            class="al-btn al-btn-ghost"
          >
            {{ isFr ? 'Voir le JSON brut' : 'Inspect raw JSON' }}
            <ExternalLink :size="14" aria-hidden="true" />
          </a>
        </div>
      </div>

      <div class="al-info-card">
        <h2>
          {{ isFr ? 'Scénario de test en 60 secondes' : '60-Second Verification Checklist' }}
        </h2>
        <ol class="al-checklist">
          <li>
            <strong>{{ isFr ? 'Rechercher' : 'Search' }} :</strong>
            {{
              isFr
                ? 'Tapez « Sintel » ou « demo » dans AnimeLab pour afficher les 4 films ouverts.'
                : 'Search for “Sintel” or “demo” in AnimeLab to browse all 4 open films.'
            }}
          </li>
          <li>
            <strong>{{ isFr ? 'Sous-titres & lecture' : 'Stream & subtitles' }} :</strong>
            {{
              isFr
                ? 'Ouvrez Sintel (MP4) et basculez en direct entre les pistes WebVTT English et Français.'
                : 'Open Sintel (MP4) and switch live between English and Français WebVTT tracks.'
            }}
          </li>
          <li>
            <strong>{{ isFr ? 'Téléchargement MKV' : 'Multi-track MKV download' }} :</strong>
            {{
              isFr
                ? 'Mettez Sintel en file au format MKV softsub pour vérifier le muxing FFmpeg local.'
                : 'Queue Sintel with softsub MKV output to verify local FFmpeg subtitle muxing.'
            }}
          </li>
          <li>
            <strong>{{ isFr ? 'Mode avion' : 'Airplane mode' }} :</strong>
            {{
              isFr
                ? 'Coupez le réseau et relancez l’épisode téléchargé directement depuis votre Bibliothèque.'
                : 'Disconnect your network and replay the downloaded episode directly from Library.'
            }}
          </li>
        </ol>
      </div>
    </section>
  </div>
</template>

<style scoped>
.al-demo-shell {
  margin: 0.75rem 0 2.5rem;
}

.al-demo-intro {
  margin-bottom: 24px;
}

.al-demo-badges {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-bottom: 12px;
}

.al-demo-pill {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 5px 12px;
  border-radius: 999px;
  font-size: 0.8rem;
  font-weight: 700;
  color: var(--vp-c-brand-1);
  background: var(--vp-c-brand-soft);
}

.al-demo-pill-muted {
  color: var(--vp-c-text-2);
  background: var(--vp-c-bg-soft);
  border: 1px solid var(--al-card-border);
  font-weight: 600;
}

.al-demo-subtitle {
  margin: 0;
  max-width: 780px;
  font-size: 0.98rem;
  line-height: 1.6;
  color: var(--vp-c-text-2);
}

/* Live interactive player panel */
.al-player-panel {
  margin-bottom: 28px;
  padding: 20px;
  border-radius: 16px;
  background: var(--vp-c-bg-soft);
  border: 1.5px solid var(--vp-c-brand-1);
  box-shadow: var(--al-card-shadow);
}

.al-player-header {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 14px;
}

.al-player-kicker {
  display: block;
  font-size: 0.76rem;
  font-weight: 700;
  text-transform: uppercase;
  letter-spacing: 0.06em;
  color: var(--vp-c-brand-1);
  margin-bottom: 2px;
}

.al-player-header h2 {
  margin: 0;
  padding: 0;
  border: 0;
  font-size: 1.2rem;
}

.al-close-btn {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 6px 12px;
  border-radius: 8px;
  font-size: 0.84rem;
  font-weight: 600;
  color: var(--vp-c-text-2);
  background: var(--vp-c-bg);
  border: 1px solid var(--al-card-border);
  cursor: pointer;
}

.al-close-btn:hover {
  color: var(--vp-c-text-1);
  border-color: var(--vp-c-brand-1);
}

.al-player-media {
  border-radius: 12px;
  overflow: hidden;
  background: #070b0d;
  margin-bottom: 14px;
}

.al-video-el {
  width: 100%;
  max-height: 520px;
  display: block;
  background: #000;
}

.al-mkv-notice {
  padding: 36px 24px;
  text-align: center;
  color: var(--vp-c-text-2);
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 12px;
}

.al-mkv-notice p {
  margin: 0;
  max-width: 520px;
  font-size: 0.92rem;
}

.al-player-controls-bar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.al-quality-group {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}

.al-bar-label {
  font-size: 0.82rem;
  font-weight: 600;
  color: var(--vp-c-text-2);
}

.al-chip-btn {
  padding: 5px 11px;
  border-radius: 999px;
  font-size: 0.8rem;
  font-weight: 600;
  border: 1px solid var(--al-card-border);
  background: var(--vp-c-bg);
  color: var(--vp-c-text-1);
  cursor: pointer;
}

.al-chip-btn:hover {
  border-color: var(--vp-c-brand-1);
  color: var(--vp-c-brand-1);
}

.al-chip-btn.active {
  background: var(--vp-c-brand-1);
  border-color: var(--vp-c-brand-1);
  color: #091416;
}

:global(html:not(.dark)) .al-chip-btn.active {
  color: #ffffff;
}

.al-player-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

/* Catalog grid */
.al-catalog-section {
  margin-bottom: 32px;
}

.al-section-row {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 16px;
}

.al-section-row h2 {
  margin: 0;
  padding: 0;
  border: 0;
  font-size: 1.25rem;
}

.al-section-hint {
  font-size: 0.84rem;
  color: var(--vp-c-text-2);
}

.al-films-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(240px, 1fr));
  gap: 18px;
}

.al-film-card {
  display: flex;
  flex-direction: column;
  border-radius: 16px;
  overflow: hidden;
  background: var(--vp-c-bg-soft);
  border: 1px solid var(--al-card-border);
  cursor: pointer;
  transition:
    transform 0.18s ease,
    border-color 0.18s ease,
    box-shadow 0.18s ease;
}

.al-film-card:hover,
.al-film-card:focus-visible {
  transform: translateY(-3px);
  border-color: var(--vp-c-brand-1);
  box-shadow: var(--al-card-shadow);
  outline: none;
}

.al-film-card.selected {
  border-color: var(--vp-c-brand-1);
  box-shadow: 0 0 0 2px var(--vp-c-brand-soft);
}

.al-film-artwork {
  position: relative;
  aspect-ratio: 16 / 10;
  padding: 14px;
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  overflow: hidden;
}

.al-art-orb {
  position: absolute;
  width: 150px;
  height: 150px;
  right: -24px;
  top: -28px;
  border-radius: 50%;
  opacity: 0.24;
  filter: blur(26px);
  pointer-events: none;
}

.al-art-ring {
  position: absolute;
  width: 120px;
  height: 120px;
  right: 16px;
  top: 14px;
  border-radius: 50%;
  border: 1.5px solid;
  opacity: 0.26;
  pointer-events: none;
}

.al-art-top {
  position: relative;
  z-index: 1;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.al-art-license,
.al-art-sub-badge {
  display: inline-flex;
  align-items: center;
  padding: 3px 9px;
  border-radius: 999px;
  font-size: 0.7rem;
  font-weight: 700;
  letter-spacing: 0.03em;
  color: #f4fbfc;
  background: rgba(9, 18, 22, 0.62);
  border: 1px solid rgba(255, 255, 255, 0.18);
  backdrop-filter: blur(6px);
}

.al-art-play {
  position: absolute;
  left: 50%;
  top: 50%;
  transform: translate(-50%, -50%) scale(0.94);
  z-index: 2;
  width: 48px;
  height: 48px;
  border-radius: 50%;
  display: flex;
  align-items: center;
  justify-content: center;
  color: #ffffff;
  background: rgba(9, 20, 24, 0.72);
  border: 1.5px solid rgba(255, 255, 255, 0.34);
  transition:
    transform 0.18s ease,
    background-color 0.18s ease,
    border-color 0.18s ease;
}

.al-film-card:hover .al-art-play,
.al-film-card.selected .al-art-play {
  transform: translate(-50%, -50%) scale(1.05);
  background: var(--vp-c-brand-1);
  border-color: var(--vp-c-brand-1);
  color: #091416;
}

.al-art-bottom {
  position: relative;
  z-index: 1;
  display: flex;
  flex-direction: column;
}

.al-art-studio {
  font-size: 0.68rem;
  font-weight: 700;
  text-transform: uppercase;
  letter-spacing: 0.08em;
  color: rgba(255, 255, 255, 0.76);
}

.al-art-title {
  font-size: 1.18rem;
  font-weight: 800;
  color: #ffffff;
  line-height: 1.2;
}

.al-film-body {
  padding: 15px;
  display: flex;
  flex-direction: column;
  flex: 1;
}

.al-film-desc {
  margin: 0 0 12px;
  font-size: 0.85rem;
  line-height: 1.5;
  color: var(--vp-c-text-2);
  flex: 1;
}

.al-film-meta {
  display: flex;
  flex-direction: column;
  gap: 5px;
  font-size: 0.78rem;
  color: var(--vp-c-text-1);
  margin-bottom: 14px;
}

.al-film-meta span {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}

.al-film-footer {
  display: flex;
  align-items: center;
  gap: 8px;
  padding-top: 10px;
  border-top: 1px solid var(--al-card-border);
}

.al-card-play-btn {
  flex: 1;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  padding: 8px 12px;
  border-radius: 9px;
  font-size: 0.84rem;
  font-weight: 700;
  background: var(--vp-c-brand-1);
  color: #091416;
  border: 0;
  cursor: pointer;
}

:global(html:not(.dark)) .al-card-play-btn {
  color: #ffffff;
}

.al-card-play-btn:hover {
  background: var(--vp-c-brand-2);
}

.al-card-dl-link {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 7px 11px;
  border-radius: 9px;
  font-size: 0.82rem;
  font-weight: 600;
  text-decoration: none;
  color: var(--vp-c-text-1) !important;
  background: var(--vp-c-bg);
  border: 1px solid var(--al-card-border);
}

.al-card-dl-link:hover {
  border-color: var(--vp-c-brand-1);
  color: var(--vp-c-brand-1) !important;
}

/* Bottom 2-column import & checklist */
.al-import-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(320px, 1fr));
  gap: 18px;
}

.al-info-card {
  padding: 22px;
  border-radius: 16px;
  background: var(--vp-c-bg-soft);
  border: 1px solid var(--al-card-border);
  display: flex;
  flex-direction: column;
}

.al-info-card h2 {
  margin: 0 0 10px;
  padding: 0;
  border: 0;
  font-size: 1.15rem;
}

.al-info-lead {
  margin: 0 0 14px;
  font-size: 0.9rem;
  line-height: 1.55;
  color: var(--vp-c-text-2);
}

.al-url-stack {
  display: flex;
  flex-direction: column;
  gap: 10px;
  margin-bottom: 16px;
}

.al-url-label {
  display: block;
  font-size: 0.76rem;
  font-weight: 700;
  color: var(--vp-c-text-2);
  margin-bottom: 4px;
}

.al-url-box {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 8px 11px;
  border-radius: 10px;
  background: var(--vp-c-bg);
  border: 1px solid var(--al-card-border);
}

.al-url-box code {
  font-size: 0.8rem;
  overflow-wrap: anywhere;
  background: none;
  padding: 0;
  color: var(--vp-c-text-1);
}

.al-copy-btn {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  flex-shrink: 0;
  padding: 5px 10px;
  border-radius: 8px;
  font-size: 0.8rem;
  font-weight: 600;
  border: 1px solid var(--al-card-border);
  background: var(--vp-c-bg-soft);
  color: var(--vp-c-text-1);
  cursor: pointer;
}

.al-copy-btn:hover {
  border-color: var(--vp-c-brand-1);
  color: var(--vp-c-brand-1);
}

.al-info-actions {
  margin-top: auto;
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
}

.al-btn {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  padding: 8px 15px;
  border-radius: 10px;
  font-size: 0.86rem;
  font-weight: 600;
  text-decoration: none;
  border: 1px solid transparent;
  cursor: pointer;
}

.al-btn-primary {
  background: var(--vp-c-brand-1);
  color: #091416 !important;
}

:global(html:not(.dark)) .al-btn-primary {
  color: #ffffff !important;
}

.al-btn-primary:hover {
  background: var(--vp-c-brand-2);
}

.al-btn-secondary {
  background: var(--vp-c-bg);
  color: var(--vp-c-text-1) !important;
  border-color: var(--al-card-border);
}

.al-btn-secondary:hover {
  border-color: var(--vp-c-brand-1);
  color: var(--vp-c-brand-1) !important;
}

.al-btn-ghost {
  background: transparent;
  color: var(--vp-c-text-2) !important;
  border-color: var(--al-card-border);
}

.al-btn-ghost:hover {
  color: var(--vp-c-brand-1) !important;
  border-color: var(--vp-c-brand-1);
}

.al-checklist {
  margin: 4px 0 0;
  padding-left: 20px;
  display: flex;
  flex-direction: column;
  gap: 10px;
  font-size: 0.9rem;
  line-height: 1.55;
  color: var(--vp-c-text-2);
}

.al-checklist strong {
  color: var(--vp-c-text-1);
}
</style>
