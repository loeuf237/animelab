<script setup lang="ts">
import { computed, ref } from 'vue'
import { Check, Copy, Download, ExternalLink, Film, Play, ShieldCheck, Subtitles } from 'lucide-vue-next'

const props = withDefaults(
  defineProps<{
    lang?: 'en' | 'fr'
  }>(),
  { lang: 'en' },
)

const isFr = computed(() => props.lang === 'fr')

const MANIFEST_URL = 'https://getanimelab.pages.dev/demo/open-animation.json'
const MARKETPLACE_URL = 'https://getanimelab.pages.dev/demo/marketplace.json'

const copiedTarget = ref<'manifest' | 'marketplace' | null>(null)
const showPreview = ref(false)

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

const films = computed(() =>
  isFr.value
    ? [
        {
          id: 'sintel',
          title: 'Sintel',
          license: 'CC-BY 3.0 · Blender Foundation',
          poster: '/demo/posters/sintel.svg',
          formats: 'MP4 (1080p / 720p / 480p) & MKV HD',
          subtitles: 'Sous-titres WebVTT EN + FR inclus',
          desc: 'Idéal pour tester la sélection de résolution, les sous-titres multi-langues, le muxing FFmpeg en MKV et la lecture hors-ligne.',
        },
        {
          id: 'big-buck-bunny',
          title: 'Big Buck Bunny',
          license: 'CC-BY 3.0 · Blender Foundation',
          poster: '/demo/posters/big-buck-bunny.svg',
          formats: '1080p / 720p / 480p HD',
          subtitles: 'Sous-titres WebVTT EN + FR inclus',
          desc: 'Court-métrage léger et rapide à télécharger pour vérifier la file de téléchargement et la bascule de pistes.',
        },
        {
          id: 'elephants-dream',
          title: 'Elephants Dream',
          license: 'CC-BY 2.5 · Blender Foundation',
          poster: '/demo/posters/elephants-dream.svg',
          formats: 'Film complet 720p / 480p',
          subtitles: 'Flux direct H.264 / AAC',
          desc: 'Premier film ouvert de la Blender Foundation, parfait pour tester un téléchargement complet et la reprise de lecture.',
        },
        {
          id: 'tears-of-steel',
          title: 'Tears of Steel',
          license: 'CC-BY 3.0 · Blender Foundation',
          poster: '/demo/posters/tears-of-steel.svg',
          formats: 'Film complet 720p HD',
          subtitles: 'Flux direct H.264 / AAC',
          desc: 'Court-métrage de science-fiction sous licence libre pour tester le lecteur intégré et les lecteurs externes (mpv / VLC).',
        },
      ]
    : [
        {
          id: 'sintel',
          title: 'Sintel',
          license: 'CC-BY 3.0 · Blender Foundation',
          poster: '/demo/posters/sintel.svg',
          formats: 'MP4 (1080p / 720p / 480p) & HD MKV',
          subtitles: 'EN + FR WebVTT subtitles included',
          desc: 'Best sample for testing resolution switching, multi-language subtitles, FFmpeg MKV muxing, and offline playback.',
        },
        {
          id: 'big-buck-bunny',
          title: 'Big Buck Bunny',
          license: 'CC-BY 3.0 · Blender Foundation',
          poster: '/demo/posters/big-buck-bunny.svg',
          formats: '1080p / 720p / 480p HD',
          subtitles: 'EN + FR WebVTT subtitles included',
          desc: 'Lightweight animated short ideal for quick queue, pause/resume, and subtitle track checks.',
        },
        {
          id: 'elephants-dream',
          title: 'Elephants Dream',
          license: 'CC-BY 2.5 · Blender Foundation',
          poster: '/demo/posters/elephants-dream.svg',
          formats: 'Full short film 720p / 480p',
          subtitles: 'Direct H.264 / AAC stream',
          desc: 'The Blender Foundation’s first open movie — great for testing full-length downloads and resume position.',
        },
        {
          id: 'tears-of-steel',
          title: 'Tears of Steel',
          license: 'CC-BY 3.0 · Blender Foundation',
          poster: '/demo/posters/tears-of-steel.svg',
          formats: 'Full short film 720p HD',
          subtitles: 'Direct H.264 / AAC stream',
          desc: 'Creative Commons sci-fi short film to test the built-in player and external player handoff (mpv / VLC).',
        },
      ],
)
</script>

<template>
  <div class="al-demo-page">
    <!-- Quick Action Card: How to load inside AnimeLab -->
    <section class="al-demo-hero-card">
      <div class="al-demo-badges">
        <span class="al-demo-pill">
          <ShieldCheck :size="14" aria-hidden="true" />
          {{ isFr ? '100 % libre de droits (Creative Commons CC-BY)' : '100% Legal & Open (Creative Commons CC-BY)' }}
        </span>
        <span class="al-demo-pill al-demo-pill-muted">
          {{ isFr ? 'Desktop · Docker · Android (Full / Standard / Core)' : 'Desktop · Docker · Android (Full / Standard / Core)' }}
        </span>
      </div>

      <h2>
        {{
          isFr
            ? 'Charger la démo dans AnimeLab en 30 secondes'
            : 'Load the Open Demo in AnimeLab in 30 seconds'
        }}
      </h2>
      <p class="al-demo-lead">
        {{
          isFr
            ? 'Ce catalogue utilise uniquement les films ouverts officiels de la Blender Foundation (hébergés sur download.blender.org) avec des sous-titres WebVTT EN/FR — aucun site de streaming tiers requis.'
            : 'This catalog uses only official Blender Foundation open movies (hosted on download.blender.org) paired with EN/FR WebVTT subtitles — zero third-party streaming sites required.'
        }}
      </p>

      <ol class="al-demo-steps">
        <li>
          <strong>{{ isFr ? 'Installez et ouvrez AnimeLab' : 'Install and open AnimeLab' }}</strong>
          ({{ isFr ? 'Android, Desktop ou Docker' : 'Android, Desktop, or Docker' }}).
        </li>
        <li>
          {{ isFr ? 'Allez dans' : 'Open' }}
          <strong>{{ isFr ? 'Extensions → Seanime' : 'Extensions → Seanime' }}</strong>.
        </li>
        <li>
          {{
            isFr
              ? 'Cliquez sur le bouton « Charger la démo libre » (dans les builds incluant la PR #136) ou collez l’URL du manifeste ci-dessous dans « Installer le manifeste » :'
              : 'Click “Load Open Demo” (in builds including PR #136) or paste the manifest URL below into “Install manifest”:'
          }}
        </li>
      </ol>

      <div class="al-url-stack">
        <div class="al-url-item">
          <span class="al-url-label">
            {{ isFr ? 'URL du manifeste direct (recommandé)' : 'Direct Manifest URL (recommended)' }}
          </span>
          <div class="al-url-box">
            <code>{{ MANIFEST_URL }}</code>
            <button
              type="button"
              class="al-copy-btn"
              @click="copyUrl(MANIFEST_URL, 'manifest')"
            >
              <Check v-if="copiedTarget === 'manifest'" :size="15" aria-hidden="true" />
              <Copy v-else :size="15" aria-hidden="true" />
              <span>{{ copiedTarget === 'manifest' ? (isFr ? 'Copié' : 'Copied') : (isFr ? 'Copier' : 'Copy') }}</span>
            </button>
          </div>
        </div>

        <div class="al-url-item">
          <span class="al-url-label">
            {{ isFr ? 'URL Marketplace Seanime (alternative)' : 'Seanime Marketplace URL (alternative)' }}
          </span>
          <div class="al-url-box">
            <code>{{ MARKETPLACE_URL }}</code>
            <button
              type="button"
              class="al-copy-btn"
              @click="copyUrl(MARKETPLACE_URL, 'marketplace')"
            >
              <Check v-if="copiedTarget === 'marketplace'" :size="15" aria-hidden="true" />
              <Copy v-else :size="15" aria-hidden="true" />
              <span>{{ copiedTarget === 'marketplace' ? (isFr ? 'Copié' : 'Copied') : (isFr ? 'Copier' : 'Copy') }}</span>
            </button>
          </div>
        </div>
      </div>

      <div class="al-demo-cta-row">
        <a :href="isFr ? '/fr/download' : '/download'" class="al-demo-btn al-demo-btn-primary">
          <Download :size="16" aria-hidden="true" />
          {{ isFr ? 'Télécharger AnimeLab v2.0.0' : 'Download AnimeLab v2.0.0' }}
        </a>
        <button
          type="button"
          class="al-demo-btn al-demo-btn-secondary"
          @click="showPreview = !showPreview"
        >
          <Play :size="16" aria-hidden="true" />
          {{
            showPreview
              ? isFr
                ? 'Masquer l’aperçu vidéo Sintel'
                : 'Hide Sintel browser preview'
              : isFr
                ? 'Prévisualiser Sintel (CC-BY) ici'
                : 'Preview Sintel (CC-BY) right here'
          }}
        </button>
        <a
          :href="MANIFEST_URL"
          target="_blank"
          rel="noopener noreferrer"
          class="al-demo-btn al-demo-btn-ghost"
        >
          {{ isFr ? 'Voir le JSON brut' : 'Inspect raw JSON' }}
          <ExternalLink :size="14" aria-hidden="true" />
        </a>
      </div>

      <div v-if="showPreview" class="al-preview-box">
        <video
          controls
          preload="metadata"
          crossorigin="anonymous"
          class="al-preview-video"
        >
          <source
            src="https://download.blender.org/durian/trailer/sintel_trailer-720p.mp4"
            type="video/mp4"
          />
          <track
            kind="subtitles"
            src="/demo/subtitles/sintel-en.vtt"
            srclang="en"
            label="English"
            :default="!isFr"
          />
          <track
            kind="subtitles"
            src="/demo/subtitles/sintel-fr.vtt"
            srclang="fr"
            label="Français"
            :default="isFr"
          />
        </video>
        <p class="al-preview-note">
          {{
            isFr
              ? 'Flux officiel Blender Foundation (CC-BY 3.0) avec pistes WebVTT EN/FR servies depuis getanimelab.pages.dev/demo/.'
              : 'Official Blender Foundation stream (CC-BY 3.0) with EN/FR WebVTT subtitle tracks served from getanimelab.pages.dev/demo/.'
          }}
        </p>
      </div>
    </section>

    <!-- Included Films Grid -->
    <section class="al-demo-catalog-section">
      <h2>
        {{
          isFr
            ? 'Contenu inclus dans le catalogue de démo (4 films libres)'
            : 'What’s inside the Open Demo catalog (4 open films)'
        }}
      </h2>
      <div class="al-films-grid">
        <article v-for="film in films" :key="film.id" class="al-film-card">
          <img :src="film.poster" :alt="film.title" class="al-film-poster" loading="lazy" />
          <div class="al-film-body">
            <span class="al-film-license">{{ film.license }}</span>
            <h3>{{ film.title }}</h3>
            <p class="al-film-desc">{{ film.desc }}</p>
            <div class="al-film-meta">
              <span><Film :size="14" aria-hidden="true" /> {{ film.formats }}</span>
              <span><Subtitles :size="14" aria-hidden="true" /> {{ film.subtitles }}</span>
            </div>
          </div>
        </article>
      </div>
    </section>
  </div>
</template>

<style scoped>
.al-demo-page {
  margin: 1.5rem 0 2.5rem;
}

.al-demo-hero-card {
  padding: 24px;
  border-radius: 16px;
  background: var(--vp-c-bg-soft);
  border: 1px solid var(--al-card-border);
  margin-bottom: 28px;
}

.al-demo-badges {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-bottom: 14px;
}

.al-demo-pill {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 4px 11px;
  border-radius: 999px;
  font-size: 0.78rem;
  font-weight: 700;
  color: var(--vp-c-brand-1);
  background: var(--vp-c-brand-soft);
}

.al-demo-pill-muted {
  color: var(--vp-c-text-2);
  background: var(--vp-c-bg);
  border: 1px solid var(--al-card-border);
  font-weight: 600;
}

.al-demo-hero-card h2 {
  margin: 0 0 8px;
  padding: 0;
  border: 0;
  font-size: 1.35rem;
}

.al-demo-lead {
  margin: 0 0 14px;
  color: var(--vp-c-text-2);
  font-size: 0.94rem;
  line-height: 1.55;
}

.al-demo-steps {
  margin: 0 0 18px;
  padding-left: 20px;
  display: flex;
  flex-direction: column;
  gap: 6px;
  font-size: 0.92rem;
  color: var(--vp-c-text-1);
}

.al-url-stack {
  display: flex;
  flex-direction: column;
  gap: 12px;
  margin-bottom: 18px;
}

.al-url-label {
  display: block;
  font-size: 0.78rem;
  font-weight: 700;
  color: var(--vp-c-text-2);
  margin-bottom: 5px;
}

.al-url-box {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 9px 12px;
  border-radius: 10px;
  background: var(--vp-c-bg);
  border: 1px solid var(--al-card-border);
}

.al-url-box code {
  font-size: 0.84rem;
  overflow-wrap: anywhere;
  background: none;
  padding: 0;
  color: var(--vp-c-text-1);
}

.al-copy-btn {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  flex-shrink: 0;
  padding: 6px 12px;
  border-radius: 8px;
  font-size: 0.82rem;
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

.al-demo-cta-row {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
}

.al-demo-btn {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  padding: 9px 16px;
  border-radius: 10px;
  font-size: 0.88rem;
  font-weight: 600;
  text-decoration: none;
  cursor: pointer;
  border: 1px solid transparent;
}

.al-demo-btn-primary {
  background: var(--vp-c-brand-1);
  color: #091416 !important;
}

:global(html:not(.dark)) .al-demo-btn-primary {
  color: #ffffff !important;
}

.al-demo-btn-primary:hover {
  background: var(--vp-c-brand-2);
}

.al-demo-btn-secondary {
  background: var(--vp-c-bg);
  color: var(--vp-c-text-1);
  border-color: var(--al-card-border);
}

.al-demo-btn-secondary:hover {
  border-color: var(--vp-c-brand-1);
  color: var(--vp-c-brand-1);
}

.al-demo-btn-ghost {
  background: transparent;
  color: var(--vp-c-text-2) !important;
  border-color: var(--al-card-border);
}

.al-demo-btn-ghost:hover {
  color: var(--vp-c-brand-1) !important;
  border-color: var(--vp-c-brand-1);
}

.al-preview-box {
  margin-top: 18px;
  padding-top: 16px;
  border-top: 1px solid var(--al-card-border);
}

.al-preview-video {
  width: 100%;
  max-height: 440px;
  border-radius: 12px;
  background: #000;
  display: block;
}

.al-preview-note {
  margin: 8px 0 0;
  font-size: 0.82rem;
  color: var(--vp-c-text-2);
}

.al-demo-catalog-section h2 {
  margin: 0 0 16px;
  padding: 0;
  border: 0;
  font-size: 1.28rem;
}

.al-films-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(260px, 1fr));
  gap: 16px;
}

.al-film-card {
  display: flex;
  flex-direction: column;
  border-radius: 14px;
  overflow: hidden;
  background: var(--vp-c-bg-soft);
  border: 1px solid var(--al-card-border);
}

.al-film-poster {
  width: 100%;
  aspect-ratio: 16 / 10;
  object-fit: cover;
  object-position: center 12%;
  display: block;
  background: #0b1517;
}

.al-film-body {
  padding: 16px;
  display: flex;
  flex-direction: column;
  flex: 1;
}

.al-film-license {
  font-size: 0.74rem;
  font-weight: 700;
  color: var(--vp-c-brand-1);
  margin-bottom: 4px;
}

.al-film-body h3 {
  margin: 0 0 6px;
  font-size: 1.05rem;
}

.al-film-desc {
  margin: 0 0 12px;
  font-size: 0.86rem;
  line-height: 1.5;
  color: var(--vp-c-text-2);
  flex: 1;
}

.al-film-meta {
  display: flex;
  flex-direction: column;
  gap: 5px;
  font-size: 0.8rem;
  color: var(--vp-c-text-1);
}

.al-film-meta span {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}
</style>
