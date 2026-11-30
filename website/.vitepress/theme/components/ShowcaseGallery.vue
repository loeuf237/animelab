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
          label: 'Accueil & Découverte',
          caption: 'Tableau de bord sombre avec dernières sorties et reprise rapide.',
          alt: 'Tableau de bord AnimeLab en mode sombre avec dernières sorties par source',
        },
        {
          id: 'hero',
          src: '/showcase/light-hero.png',
          label: 'Fiche & Mode clair',
          caption: 'Carte héroïque repensée avec fond flouté ambiant et mode clair contrasté.',
          alt: 'Page détail animé AnimeLab en thème clair avec couverture ambiante floutée',
        },
        {
          id: 'mobile',
          src: '/showcase/mobile-android.png',
          label: 'Application Android',
          caption: 'Interface tactile adaptée sur Android avec lecteur intégré et navigation basse.',
          alt: 'Captures de l’application Android AnimeLab sur mobile',
        },
        {
          id: 'batch',
          src: '/showcase/batch-download.png',
          label: 'Sélection Batch',
          caption: 'Mise en file par lots avec isolation stricte VF, VOSTFR, VO et profils MP4/MKV.',
          alt: 'Modale de téléchargement par lots AnimeLab avec sélection d’épisodes et langues',
        },
        {
          id: 'autodl',
          src: '/showcase/library-autodl.png',
          label: 'Bibliothèque & Auto-DL',
          caption: 'Favoris persistés hors ligne et surveillance automatique des nouveaux épisodes.',
          alt: 'Bibliothèque AnimeLab avec suivi automatique Auto-DL et couverture locale',
        },
        {
          id: 'extensions',
          src: '/showcase/extensions.png',
          label: 'Extensions',
          caption: 'Dépôts Aniyomi/Anikku et extensions Seanime JS/TS gérés au même endroit.',
          alt: 'Explorateur d’extensions AnimeLab prenant en charge Aniyomi et Seanime',
        },
        {
          id: 'themes',
          src: '/showcase/themes-palettes.png',
          label: '5 Palettes',
          caption: 'Thèmes sombre, clair ou système avec 5 palettes dont Teal et AMOLED.',
          alt: 'Sélecteur de thèmes et palettes de couleurs dans AnimeLab',
        },
      ]
    : [
        {
          id: 'dashboard',
          src: '/showcase/home-dashboard.png',
          label: 'Home Dashboard',
          caption: 'Dark Teal dashboard with per-source release carousels and quick resume.',
          alt: 'AnimeLab dark theme home dashboard showing latest releases across sources',
        },
        {
          id: 'hero',
          src: '/showcase/light-hero.png',
          label: 'Detail & Light Mode',
          caption: 'Ambient blurred cover hero card with high-contrast Light & Dark tokens.',
          alt: 'AnimeLab anime detail hero card in Light mode with blurred ambient artwork',
        },
        {
          id: 'mobile',
          src: '/showcase/mobile-android.png',
          label: 'Android Mobile UI',
          caption: 'Touch-friendly Android standalone app with embedded engine and instant SPA shell.',
          alt: 'AnimeLab standalone Android app mobile screens',
        },
        {
          id: 'batch',
          src: '/showcase/batch-download.png',
          label: 'Batch Download',
          caption: 'Season batch modal with strict DUB/SUB/VF/VOSTFR edition isolation.',
          alt: 'AnimeLab batch episode selection modal with output profile options',
        },
        {
          id: 'autodl',
          src: '/showcase/library-autodl.png',
          label: 'Library & Auto-DL',
          caption: 'Offline SQLite series detail cache and per-series Auto-DL monitoring.',
          alt: 'AnimeLab library view showing Auto-DL tracking and offline metadata',
        },
        {
          id: 'extensions',
          src: '/showcase/extensions.png',
          label: 'Extensions Hub',
          caption: 'Manage Aniyomi/Anikku repositories and Seanime JS/TS extensions together.',
          alt: 'AnimeLab Extensions explorer supporting Aniyomi and Seanime repositories',
        },
        {
          id: 'themes',
          src: '/showcase/themes-palettes.png',
          label: '5 Color Palettes',
          caption: 'Dark, Light, and System themes across Classic, Teal, Lavender, Ember & AMOLED.',
          alt: 'AnimeLab appearance settings showing all 5 color palettes',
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
            ? 'Parcourez les captures réelles de la v0.3.2 sur bureau et mobile Android.'
            : 'Explore real screenshots across Desktop, Web/PWA, and the standalone Android app.'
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
          loading="lazy"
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
