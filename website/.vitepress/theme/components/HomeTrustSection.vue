<script setup lang="ts">
import { computed } from 'vue'
import { CheckCircle2, Compass, Download, HardDrive, ShieldCheck, XCircle } from 'lucide-vue-next'

const props = withDefaults(
  defineProps<{
    lang?: 'en' | 'fr'
  }>(),
  { lang: 'en' },
)

const isFr = computed(() => props.lang === 'fr')

const steps = computed(() =>
  isFr.value
    ? [
        {
          num: '01',
          title: 'Installer sur votre appareil',
          desc: 'APK Android ARM64 autonome (Core, Standard ou Complète), archive Desktop (Windows/Linux/macOS) ou conteneur Docker Compose.',
          link: '/fr/download',
          linkText: 'Voir les téléchargements',
        },
        {
          num: '02',
          title: 'Connecter la démo libre ou vos dépôts',
          desc: 'Testez en un clic le catalogue libre CC-BY (Blender Studio) ou importez vos dépôts compatibles Aniyomi/Anikku et Seanime.',
          link: '/fr/demo',
          linkText: 'Essayer la démo libre (CC-BY)',
        },
        {
          num: '03',
          title: 'Télécharger en MKV & regarder hors-ligne',
          desc: 'File intelligente avec muxing FFmpeg multi-audio/sous-titres, lecture locale prioritaire et bibliothèque SQLite 100 % locale.',
          link: '/fr/docs/guides/getting-started',
          linkText: 'Guide de prise en main',
        },
      ]
    : [
        {
          num: '01',
          title: 'Install on your device',
          desc: 'Standalone Android ARM64 APK (Core, Standard, or Full), portable Desktop package (Windows/Linux/macOS), or Docker Compose.',
          link: '/download',
          linkText: 'View downloads',
        },
        {
          num: '02',
          title: 'Load the Open Demo or your own repos',
          desc: 'Try the one-click CC-BY Blender Studio demo catalog or import your existing Aniyomi/Anikku and Seanime repositories.',
          link: '/demo',
          linkText: 'Try Open Demo (CC-BY)',
        },
        {
          num: '03',
          title: 'Download MKV & watch offline',
          desc: 'Smart download queue with multi-audio & subtitle FFmpeg muxing, local-first playback, and a 100% local SQLite library.',
          link: '/docs/guides/getting-started',
          linkText: 'Getting started',
        },
      ],
)

const isList = computed(() =>
  isFr.value
    ? [
        'Logiciel libre sous licence GPL-3.0-only, code source et builds CI publiquement auditables.',
        'Gestionnaire de bibliothèque hors-ligne, téléchargeur par lots MKV multipistes et serveur familial Docker.',
        'Cœur découplé compatible avec les écosystèmes Aniyomi/Anikku/Animiru et Seanime JS/TS.',
        'Pleine propriété locale : vos fichiers MKV/MP4, sous-titres et base SQLite restent sur votre disque.',
      ]
    : [
        'Free, open-source GPL-3.0-only software with publicly auditable source code and GitHub Actions builds.',
        'Offline-first library manager, multi-track MKV batch downloader, and self-hosted multi-user Docker server.',
        'Decoupled core compatible with Aniyomi/Anikku/Animiru repositories and Seanime JS/TS extensions.',
        'Full local ownership: your MKV/MP4 files, subtitles, and SQLite database live on your own storage.',
      ],
)

const isntList = computed(() =>
  isFr.value
    ? [
        'Pas un hébergeur de contenu ni un site de streaming — aucune vidéo n’est fournie par AnimeLab.',
        'Aucune affiliation avec des sites sources ou des dépôts d’extensions tiers.',
        'Zéro publicité, zéro télémétrie analytique, zéro revente de données.',
        'Aucun compte cloud obligatoire — votre bibliothèque ne dépend jamais d’un serveur central.',
      ]
    : [
        'Not a content host or streaming site — AnimeLab provides zero video files or commercial catalogs.',
        'Not affiliated with any third-party streaming site or external extension repository.',
        'Zero ads, zero analytics telemetry, and zero tracking.',
        'No mandatory cloud account — your library never depends on an external service staying online.',
      ],
)
</script>

<template>
  <div class="al-home-trust">
    <!-- 3-step onboarding flow -->
    <section class="al-trust-block">
      <div class="al-trust-head">
        <span class="al-section-eyebrow">
          {{ isFr ? 'En trois étapes' : 'Three simple steps' }}
        </span>
        <h2>
          {{
            isFr
              ? 'Du téléchargement au visionnage hors-ligne en moins de deux minutes'
              : 'From install to offline multi-track playback in minutes'
          }}
        </h2>
      </div>

      <div class="al-steps-grid">
        <article v-for="step in steps" :key="step.num" class="al-step-card">
          <span class="al-step-num">{{ step.num }}</span>
          <h3>{{ step.title }}</h3>
          <p>{{ step.desc }}</p>
          <a :href="step.link" class="al-step-link">{{ step.linkText }} →</a>
        </article>
      </div>
    </section>

    <!-- What AnimeLab Is / Isn't -->
    <section class="al-trust-block">
      <div class="al-trust-head">
        <span class="al-section-eyebrow">
          {{ isFr ? 'Positionnement & Transparence' : 'Clear Boundaries' }}
        </span>
        <h2>
          {{
            isFr
              ? 'Ce qu’AnimeLab est — et ce qu’il n’est pas'
              : 'What AnimeLab is — and what it isn’t'
          }}
        </h2>
      </div>

      <div class="al-boundary-grid">
        <article class="al-boundary-card al-boundary-is">
          <h3>
            <CheckCircle2 :size="18" aria-hidden="true" />
            {{ isFr ? 'Ce qu’AnimeLab est' : 'What AnimeLab is' }}
          </h3>
          <ul>
            <li v-for="item in isList" :key="item">{{ item }}</li>
          </ul>
        </article>

        <article class="al-boundary-card al-boundary-isnt">
          <h3>
            <XCircle :size="18" aria-hidden="true" />
            {{ isFr ? 'Ce qu’AnimeLab n’est pas' : 'What AnimeLab isn’t' }}
          </h3>
          <ul>
            <li v-for="item in isntList" :key="item">{{ item }}</li>
          </ul>
        </article>
      </div>

      <!-- Durability & editorial deep links -->
      <div class="al-durability-banner">
        <div class="al-durability-copy">
          <HardDrive :size="20" class="al-durability-icon" aria-hidden="true" />
          <div>
            <strong>
              {{
                isFr
                  ? 'Si le projet s’arrête demain, votre bibliothèque reste 100 % à vous.'
                  : 'If this project vanishes tomorrow, your library stays 100% yours.'
              }}
            </strong>
            <p>
              {{
                isFr
                  ? 'Vos épisodes sont des fichiers MKV/MP4 standards et votre historique réside dans une base SQLite locale que vous contrôlez.'
                  : 'Every downloaded episode is a standard MKV/MP4 file and your metadata lives in a local SQLite database you control.'
              }}
            </p>
          </div>
        </div>
        <div class="al-durability-links">
          <a
            :href="isFr ? '/fr/demo' : '/demo'"
            class="al-pill-link"
          >
            {{ isFr ? 'Démo libre (CC-BY)' : 'Open Demo (CC-BY)' }}
          </a>
          <a
            :href="isFr ? '/fr/docs/privacy-and-security' : '/docs/privacy-and-security'"
            class="al-pill-link"
          >
            <ShieldCheck :size="15" aria-hidden="true" />
            {{ isFr ? 'Vie privée & Sécurité' : 'Privacy & Security' }}
          </a>
          <a
            :href="isFr ? '/fr/docs/why-animelab' : '/docs/why-animelab'"
            class="al-pill-link"
          >
            <Compass :size="15" aria-hidden="true" />
            {{ isFr ? 'Pourquoi AnimeLab ?' : 'Why AnimeLab?' }}
          </a>
          <a :href="isFr ? '/fr/download' : '/download'" class="al-pill-link al-pill-primary">
            <Download :size="15" aria-hidden="true" />
            {{ isFr ? 'Télécharger v2.0.0' : 'Download v2.0.0' }}
          </a>
        </div>
      </div>
    </section>
  </div>
</template>

<style scoped>
.al-home-trust {
  max-width: 1152px;
  margin: 0 auto;
  padding: 0 24px 56px;
}

.al-trust-block {
  margin-top: 40px;
}

.al-trust-head {
  margin-bottom: 20px;
}

.al-trust-head h2 {
  margin: 0;
  border: 0;
  padding: 0;
  font-size: clamp(1.3rem, 2.2vw, 1.7rem);
  font-weight: 700;
  line-height: 1.25;
  color: var(--vp-c-text-1);
}

.al-steps-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(260px, 1fr));
  gap: 16px;
}

.al-step-card {
  display: flex;
  flex-direction: column;
  padding: 22px;
  border-radius: 14px;
  background: var(--vp-c-bg-soft);
  border: 1px solid var(--al-card-border);
}

.al-step-num {
  display: inline-block;
  font-size: 0.78rem;
  font-weight: 800;
  letter-spacing: 0.08em;
  color: var(--vp-c-brand-1);
  margin-bottom: 8px;
}

.al-step-card h3 {
  margin: 0 0 8px;
  font-size: 1rem;
  font-weight: 700;
  color: var(--vp-c-text-1);
}

.al-step-card p {
  margin: 0 0 14px;
  font-size: 0.88rem;
  line-height: 1.55;
  color: var(--vp-c-text-2);
  flex: 1;
}

.al-step-link {
  font-size: 0.86rem;
  font-weight: 600;
  color: var(--vp-c-brand-1);
  text-decoration: none;
}

.al-step-link:hover {
  text-decoration: underline;
}

.al-boundary-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(290px, 1fr));
  gap: 16px;
}

.al-boundary-card {
  padding: 22px;
  border-radius: 14px;
  background: var(--vp-c-bg-soft);
  border: 1px solid var(--al-card-border);
}

.al-boundary-card h3 {
  display: flex;
  align-items: center;
  gap: 8px;
  margin: 0 0 12px;
  font-size: 1rem;
  font-weight: 700;
}

.al-boundary-is h3 {
  color: var(--vp-c-brand-1);
}

.al-boundary-isnt h3 {
  color: var(--vp-c-text-1);
}

.al-boundary-card ul {
  margin: 0;
  padding-left: 18px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.al-boundary-card li {
  font-size: 0.88rem;
  line-height: 1.5;
  color: var(--vp-c-text-2);
}

.al-durability-banner {
  margin-top: 16px;
  padding: 20px 22px;
  border-radius: 14px;
  background: linear-gradient(135deg, var(--vp-c-brand-soft), transparent 72%);
  border: 1px solid var(--al-card-border);
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
}

.al-durability-copy {
  display: flex;
  align-items: flex-start;
  gap: 12px;
  max-width: 600px;
}

.al-durability-icon {
  color: var(--vp-c-brand-1);
  flex-shrink: 0;
  margin-top: 2px;
}

.al-durability-copy strong {
  display: block;
  font-size: 0.96rem;
  color: var(--vp-c-text-1);
  margin-bottom: 4px;
}

.al-durability-copy p {
  margin: 0;
  font-size: 0.86rem;
  line-height: 1.5;
  color: var(--vp-c-text-2);
}

.al-durability-links {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
}

.al-pill-link {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 8px 14px;
  border-radius: 999px;
  font-size: 0.84rem;
  font-weight: 600;
  text-decoration: none;
  color: var(--vp-c-text-1);
  background: var(--vp-c-bg);
  border: 1px solid var(--al-card-border);
}

.al-pill-link:hover {
  border-color: var(--vp-c-brand-1);
  color: var(--vp-c-brand-1);
}

.al-pill-primary {
  background: var(--vp-c-brand-1);
  border-color: var(--vp-c-brand-1);
  color: #091416 !important;
}

:global(html:not(.dark)) .al-pill-primary {
  color: #ffffff !important;
}

.al-pill-primary:hover {
  background: var(--vp-c-brand-2);
  border-color: var(--vp-c-brand-2);
}
</style>
