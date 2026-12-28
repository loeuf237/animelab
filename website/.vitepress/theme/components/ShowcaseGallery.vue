<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { ChevronLeft, ChevronRight, Maximize2, X } from 'lucide-vue-next'

interface Slide {
  id: string
  src: string
  label: string
  caption: string
  alt: string
}

const props = withDefaults(
  defineProps<{
    lang?: 'en' | 'fr'
  }>(),
  { lang: 'en' },
)

const isFr = computed(() => props.lang === 'fr')

const slides = computed<Slide[]>(() =>
  isFr.value
    ? [
        {
          id: 'dashboard',
          src: '/showcase/home-dashboard.png',
          label: 'Flux & Reprise',
          caption: 'Flux récent avec reprises rapides et dernières sorties issues de vos dépôts.',
          alt: 'Tableau de bord Flux AnimeLab v2.0.0 en mode sombre',
        },
        {
          id: 'hero',
          src: '/showcase/light-hero.png',
          label: 'Fiche & Mode clair',
          caption: 'Fiche animé avec fond flouté ambiant, lecteur MKV multipistes et mode clair contrasté.',
          alt: 'Page détail animé AnimeLab v2.0.0 en thème clair',
        },
        {
          id: 'mobile',
          src: '/showcase/mobile-android.png',
          label: 'Application Android',
          caption: 'Interface Material 3 autonome sur Android ARM64 avec moteur Python 3.15 embarqué.',
          alt: 'Captures de l’application Android AnimeLab v2.0.0 sur mobile',
        },
        {
          id: 'downloads',
          src: '/showcase/downloads-queue.png',
          label: 'File & MKV multipistes',
          caption: 'File intelligente avec pause/reprise, limite de débit, priorité par série et muxing MKV multi-audio.',
          alt: 'File de téléchargement AnimeLab v2.0.0 avec pistes MKV multi-audio',
        },
        {
          id: 'autodl',
          src: '/showcase/library-autodl.png',
          label: 'Bibliothèque & Auto-DL',
          caption: 'Favoris persistés hors ligne dans SQLite avec lecture locale prioritaire et suivi Auto-DL.',
          alt: 'Bibliothèque AnimeLab v2.0.0 avec favoris hors ligne',
        },
        {
          id: 'extensions',
          src: '/showcase/extensions.png',
          label: 'Extensions & JVM à la demande',
          caption: 'Cœur découplé compatible Anikku/Aniyomi et Seanime, avec runtime JVM Desktop à la demande (0 Mo embarqué).',
          alt: 'Explorateur d’extensions AnimeLab v2.0.0 avec runtime JVM optionnel',
        },
        {
          id: 'themes',
          src: '/showcase/themes-palettes.png',
          label: '7 Palettes',
          caption: 'Thèmes sombre, clair ou système avec 7 palettes dont Anikku Dark, AMOLED, Teal et Lavande.',
          alt: 'Aperçu des palettes visuelles dans AnimeLab v2.0.0',
        },
        {
          id: 'launcher',
          src: '/showcase/desktop-admin.png',
          label: 'Lanceur Desktop Qt',
          caption: 'Lanceur natif Desktop pour gérer le serveur, le runtime JVM optionnel, le mode partagé et les diagnostics.',
          alt: 'Lanceur d’administration Desktop AnimeLab v2.0.0',
        },
      ]
    : [
        {
          id: 'dashboard',
          src: '/showcase/home-dashboard.png',
          label: 'Flux & Resume',
          caption: 'Anikku Dark feed with quick resume cards and latest releases from your repositories.',
          alt: 'AnimeLab v2.0.0 Flux dashboard in dark mode',
        },
        {
          id: 'hero',
          src: '/showcase/light-hero.png',
          label: 'Detail & Light Mode',
          caption: 'Ambient blurred hero card, local-first multi-track MKV playback, and high-contrast Light mode.',
          alt: 'AnimeLab v2.0.0 anime detail hero card in Light mode',
        },
        {
          id: 'mobile',
          src: '/showcase/mobile-android.png',
          label: 'Android Mobile UI',
          caption: 'Material 3 standalone Android ARM64 app with embedded Python 3.15 engine and instant SPA shell.',
          alt: 'AnimeLab v2.0.0 standalone Android app mobile screens',
        },
        {
          id: 'downloads',
          src: '/showcase/downloads-queue.png',
          label: 'Queue & Multi-Track MKV',
          caption: 'Smart download queue with pause/resume, bandwidth limits, series priority, and FFmpeg MKV muxing.',
          alt: 'AnimeLab v2.0.0 active download queue with multi-audio MKV tasks',
        },
        {
          id: 'autodl',
          src: '/showcase/library-autodl.png',
          label: 'Library & Auto-DL',
          caption: 'Offline SQLite library persistence, local-first playback, and per-series Auto-DL monitoring.',
          alt: 'AnimeLab v2.0.0 offline library view',
        },
        {
          id: 'extensions',
          src: '/showcase/extensions.png',
          label: 'Extensions & On-Demand JVM',
          caption: 'Decoupled core supporting Anikku/Aniyomi & Seanime, with optional 0 MB-bundled Desktop JVM runtime.',
          alt: 'AnimeLab v2.0.0 Extensions explorer with optional Desktop JVM installer',
        },
        {
          id: 'themes',
          src: '/showcase/themes-palettes.png',
          label: '7 Color Palettes',
          caption: 'Dark, Light, and System themes across 7 palettes including Anikku Dark, AMOLED, Teal & Lavender.',
          alt: 'AnimeLab v2.0.0 color palettes preview',
        },
        {
          id: 'launcher',
          src: '/showcase/desktop-admin.png',
          label: 'Qt Desktop Launcher',
          caption: 'Native desktop admin launcher for server config, optional JVM runtime, shared auth, and diagnostics.',
          alt: 'AnimeLab v2.0.0 native Desktop Launcher',
        },
      ],
)

const activeIndex = ref(0)
const modalOpen = ref(false)
const activeSlide = computed(() => slides.value[activeIndex.value] ?? slides.value[0])

function prevSlide() {
  activeIndex.value = (activeIndex.value - 1 + slides.value.length) % slides.value.length
}

function nextSlide() {
  activeIndex.value = (activeIndex.value + 1) % slides.value.length
}

function onKeyDown(event: KeyboardEvent) {
  if (!modalOpen.value) return
  if (event.key === 'Escape') modalOpen.value = false
  else if (event.key === 'ArrowLeft') prevSlide()
  else if (event.key === 'ArrowRight') nextSlide()
}

onMounted(() => {
  window.addEventListener('keydown', onKeyDown)
})

onUnmounted(() => {
  window.removeEventListener('keydown', onKeyDown)
})
</script>

<template>
  <section class="al-section" :aria-label="isFr ? 'Aperçu visuel' : 'Visual showcase'">
    <div class="al-section-head">
      <span class="al-section-eyebrow">{{ isFr ? 'Aperçu de l’interface' : 'Interface Showcase' }}</span>
      <h2>
        {{
          isFr
            ? 'Pensée pour regarder, organiser et télécharger sans friction'
            : 'Designed for effortless watching, downloading, and organizing'
        }}
      </h2>
      <p>
        {{
          isFr
            ? 'Parcourez les captures synthétiques de la v2.0.0 sur bureau et mobile Android.'
            : 'Explore v2.0.0 screenshots across Desktop, Web/PWA, and the standalone Android app.'
        }}
      </p>
    </div>

    <div class="al-gallery-tabs" role="tablist">
      <button
        v-for="(slide, idx) in slides"
        :key="slide.id"
        type="button"
        role="tab"
        :aria-selected="idx === activeIndex"
        class="al-gallery-tab"
        :class="{ active: idx === activeIndex }"
        @click="activeIndex = idx"
      >
        {{ slide.label }}
      </button>
    </div>

    <div class="al-stage">
      <button
        type="button"
        class="al-nav-btn al-nav-prev"
        :aria-label="isFr ? 'Capture précédente' : 'Previous screenshot'"
        @click="prevSlide"
      >
        <ChevronLeft :size="20" />
      </button>

      <div class="al-stage-frame" @click="modalOpen = true">
        <img
          :src="activeSlide.src"
          :alt="activeSlide.alt"
          decoding="async"
          class="al-stage-img"
        />
        <button
          type="button"
          class="al-zoom-badge"
          :aria-label="isFr ? 'Agrandir la capture' : 'Expand screenshot'"
          @click.stop="modalOpen = true"
        >
          <Maximize2 :size="15" aria-hidden="true" />
          {{ isFr ? 'Agrandir' : 'Expand' }}
        </button>
      </div>

      <button
        type="button"
        class="al-nav-btn al-nav-next"
        :aria-label="isFr ? 'Capture suivante' : 'Next screenshot'"
        @click="nextSlide"
      >
        <ChevronRight :size="20" />
      </button>
    </div>

    <p class="al-stage-caption">{{ activeSlide.caption }}</p>

    <div v-if="modalOpen" class="al-modal-backdrop" role="dialog" aria-modal="true" @click="modalOpen = false">
      <div class="al-modal-box" @click.stop>
        <button
          type="button"
          class="al-modal-close"
          :aria-label="isFr ? 'Fermer' : 'Close'"
          @click="modalOpen = false"
        >
          <X :size="20" />
        </button>
        <img :src="activeSlide.src" :alt="activeSlide.alt" class="al-modal-img" />
        <div class="al-modal-bar">
          <button
            type="button"
            class="al-modal-arrow"
            :aria-label="isFr ? 'Précédent' : 'Previous'"
            @click="prevSlide"
          >
            <ChevronLeft :size="18" />
          </button>
          <span>{{ activeSlide.caption }}</span>
          <button
            type="button"
            class="al-modal-arrow"
            :aria-label="isFr ? 'Suivant' : 'Next'"
            @click="nextSlide"
          >
            <ChevronRight :size="18" />
          </button>
        </div>
      </div>
    </div>
  </section>
</template>

<style scoped>
.al-gallery-tabs {
  display: flex;
  flex-wrap: wrap;
  justify-content: center;
  gap: 8px;
  margin-bottom: 18px;
}

.al-gallery-tab {
  padding: 7px 14px;
  border-radius: 999px;
  font-size: 0.85rem;
  font-weight: 600;
  color: var(--vp-c-text-2);
  background: var(--vp-c-bg-soft);
  border: 1px solid var(--al-card-border);
  cursor: pointer;
  transition:
    color 0.16s ease,
    border-color 0.16s ease,
    background-color 0.16s ease;
}

.al-gallery-tab:hover {
  color: var(--vp-c-brand-1);
  border-color: var(--vp-c-brand-1);
}

.al-gallery-tab.active {
  color: var(--vp-c-brand-1);
  background: var(--vp-c-brand-soft);
  border-color: var(--vp-c-brand-1);
}

.al-stage {
  position: relative;
  display: flex;
  align-items: center;
  gap: 12px;
}

.al-stage-frame {
  position: relative;
  flex: 1;
  display: flex;
  align-items: center;
  justify-content: center;
  min-height: 300px;
  overflow: hidden;
  border-radius: 18px;
  border: 1px solid var(--al-card-border);
  background: var(--vp-c-bg-soft);
  box-shadow: var(--al-card-shadow);
  cursor: zoom-in;
}

.al-stage-img {
  display: block;
  width: 100%;
  max-height: 540px;
  object-fit: contain;
  margin: 0 auto;
}

.al-zoom-badge {
  position: absolute;
  right: 14px;
  bottom: 14px;
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 6px 12px;
  border-radius: 999px;
  font-size: 0.8rem;
  font-weight: 600;
  color: #f1f8f9;
  background: rgba(11, 21, 23, 0.82);
  border: 1px solid rgba(128, 211, 220, 0.4);
  cursor: pointer;
}

.al-nav-btn {
  display: none;
  align-items: center;
  justify-content: center;
  width: 40px;
  height: 40px;
  border-radius: 999px;
  border: 1px solid var(--al-card-border);
  background: var(--vp-c-bg-soft);
  color: var(--vp-c-text-1);
  cursor: pointer;
  flex-shrink: 0;
}

@media (min-width: 768px) {
  .al-nav-btn {
    display: inline-flex;
  }
}

.al-nav-btn:hover {
  border-color: var(--vp-c-brand-1);
  color: var(--vp-c-brand-1);
}

.al-stage-caption {
  text-align: center;
  margin: 12px 0 0;
  font-size: 0.92rem;
  color: var(--vp-c-text-2);
}

.al-modal-backdrop {
  position: fixed;
  inset: 0;
  z-index: 100;
  background: rgba(5, 11, 13, 0.86);
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 20px;
}

.al-modal-box {
  position: relative;
  max-width: min(1120px, 95vw);
  max-height: 92vh;
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.al-modal-close {
  position: absolute;
  top: -12px;
  right: -12px;
  width: 36px;
  height: 36px;
  border-radius: 999px;
  background: var(--vp-c-bg-elv);
  color: var(--vp-c-text-1);
  border: 1px solid var(--al-card-border);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
}

.al-modal-img {
  max-height: calc(92vh - 56px);
  width: auto;
  border-radius: 14px;
  border: 1px solid var(--al-card-border);
  object-fit: contain;
}

.al-modal-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  color: #e5f3f5;
  font-size: 0.9rem;
}

.al-modal-arrow {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  padding: 6px;
  border-radius: 999px;
  border: 1px solid rgba(128, 211, 220, 0.35);
  background: rgba(15, 27, 30, 0.85);
  color: #80d3dc;
  cursor: pointer;
}
</style>
