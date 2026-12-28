<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import {
  AlertTriangle,
  Check,
  Container,
  Copy,
  Download,
  ExternalLink,
  Laptop,
  RefreshCw,
  ShieldCheck,
  Smartphone,
  Terminal,
} from 'lucide-vue-next'

type PlatformKey =
  | 'android-full'
  | 'android-standard'
  | 'android-core'
  | 'windows'
  | 'linux'
  | 'macos-arm64'
  | 'macos-x64'
  | 'docker'

interface AssetCard {
  key: PlatformKey
  title: string
  subtitle: string
  filename: string
  url: string
  sizeLabel: string
  requirements: string
  badge?: string
  untested?: boolean
}

interface GithubAsset {
  name: string
  browser_download_url: string
  size: number
}

interface GithubRelease {
  tag_name: string
  published_at: string
  html_url: string
  assets: GithubAsset[]
}

const props = withDefaults(
  defineProps<{
    lang?: 'en' | 'fr'
  }>(),
  { lang: 'en' },
)

const isFr = computed(() => props.lang === 'fr')

const FALLBACK_VERSION = 'v2.0.0'
const FALLBACK_RELEASE_URL = 'https://github.com/loeuf237/animelab/releases/tag/v2.0.0'
const FALLBACK_SHA_URL =
  'https://github.com/loeuf237/animelab/releases/download/v2.0.0/SHA256SUMS.txt'
const FALLBACK_SIG_URL =
  'https://github.com/loeuf237/animelab/releases/download/v2.0.0/SHA256SUMS.txt.sig'
const ANDROID_CERT_SHA256 =
  'bdfde1d5b941680c8efb28f8692d894294762a9ad02292805457d5a82a3160b5'

const releaseTag = ref(FALLBACK_VERSION)
const releaseUrl = ref(FALLBACK_RELEASE_URL)
const shaUrl = ref(FALLBACK_SHA_URL)
const sigUrl = ref(FALLBACK_SIG_URL)
const publishedDate = ref('2026-12-26')
const detectedPlatform = ref<PlatformKey | null>(null)
const liveStatus = ref<'static' | 'loading' | 'live'>('static')
const copiedDocker = ref(false)
const copiedSha = ref<'unix' | 'win' | null>(null)

const liveAssets = ref<Record<string, { name: string; url: string; size: number }>>({})

function formatMiB(bytes: number): string {
  return `${(bytes / (1024 * 1024)).toFixed(1)} MiB`
}

function buildFallbackUrl(filename: string): string {
  return `https://github.com/loeuf237/animelab/releases/download/${FALLBACK_VERSION}/${filename}`
}

function resolveAsset(pattern: (name: string) => boolean, fallbackName: string, fallbackSize: string) {
  const matched = Object.values(liveAssets.value).find((item) => pattern(item.name.toLowerCase()))
  if (matched) {
    return {
      filename: matched.name,
      url: matched.url,
      sizeLabel: formatMiB(matched.size),
    }
  }
  const resolvedName = fallbackName.replace('v2.0.0', releaseTag.value)
  return {
    filename: resolvedName,
    url: buildFallbackUrl(resolvedName),
    sizeLabel: fallbackSize,
  }
}

const cards = computed<AssetCard[]>(() => {
  const tag = releaseTag.value
  const androidFull = resolveAsset(
    (n) => n.endsWith('-android-arm64.apk') && !n.includes('standard') && !n.includes('core'),
    `AnimeLab-${tag}-Android-arm64.apk`,
    '~95 MiB',
  )
  const androidStandard = resolveAsset(
    (n) => n.includes('android-standard') && n.endsWith('.apk'),
    `AnimeLab-${tag}-Android-standard-arm64.apk`,
    '~94 MiB',
  )
  const androidCore = resolveAsset(
    (n) => n.includes('android-core') && n.endsWith('.apk'),
    `AnimeLab-${tag}-Android-core-arm64.apk`,
    '~94 MiB',
  )
  const windows = resolveAsset(
    (n) => n.includes('windows') && n.endsWith('.zip'),
    `AnimeLab-${tag}-Desktop-Windows-x64.zip`,
    '~150 MiB',
  )
  const linux = resolveAsset(
    (n) => n.includes('linux') && n.endsWith('.tar.gz'),
    `AnimeLab-${tag}-Linux-x64.tar.gz`,
    '~210 MiB',
  )
  const macArm = resolveAsset(
    (n) => n.includes('macos-arm64') && n.endsWith('.zip'),
    `AnimeLab-${tag}-macOS-arm64-UNTESTED.zip`,
    '~95 MiB',
  )
  const macX64 = resolveAsset(
    (n) => n.includes('macos-x64') && n.endsWith('.zip'),
    `AnimeLab-${tag}-macOS-x64-UNTESTED.zip`,
    '~100 MiB',
  )

  return [
    {
      key: 'android-full',
      title: isFr.value ? 'Android — Complète' : 'Android — Full',
      subtitle: isFr.value
        ? 'APK ARM64 signé avec moteur Python 3.15 embarqué et support complet des extensions APK Anikku.'
        : 'Signed ARM64 APK with embedded Python 3.15 engine and full Anikku APK extension support.',
      filename: androidFull.filename,
      url: androidFull.url,
      sizeLabel: androidFull.sizeLabel,
      requirements: 'Android 10+ (API 29+) · ARM64',
      badge: isFr.value ? 'Complète' : 'Full',
    },
    {
      key: 'android-standard',
      title: 'Android — Standard',
      subtitle: isFr.value
        ? 'APK ARM64 signé sans permissions d’installation APK (recommandé si vous souhaitez limiter les alertes Play Protect).'
        : 'Signed ARM64 APK without Anikku APK install permissions (Play Protect-friendly).',
      filename: androidStandard.filename,
      url: androidStandard.url,
      sizeLabel: androidStandard.sizeLabel,
      requirements: 'Android 10+ (API 29+) · ARM64',
      badge: 'Play Protect-friendly',
    },
    {
      key: 'android-core',
      title: 'Android — Core',
      subtitle: isFr.value
        ? 'APK ARM64 vierge avec runtime Anikku et zéro dépôt préconfiguré — vous ajoutez uniquement vos dépôts.'
        : 'Clean ARM64 APK with Anikku runtime and zero bundled repositories — bring your own repos.',
      filename: androidCore.filename,
      url: androidCore.url,
      sizeLabel: androidCore.sizeLabel,
      requirements: 'Android 10+ (API 29+) · ARM64',
      badge: isFr.value ? 'Cœur vierge' : 'Clean Core',
    },
    {
      key: 'windows',
      title: 'Windows (x64)',
      subtitle: isFr.value
        ? 'Fenêtre native WebView2 + lanceur Qt (0 Mo de JVM empaqueté par défaut).'
        : 'Native WebView2 window + Qt launcher (0 MB JVM bundled by default).',
      filename: windows.filename,
      url: windows.url,
      sizeLabel: windows.sizeLabel,
      requirements: 'Windows 10 / 11 · x64',
    },
    {
      key: 'linux',
      title: 'Linux (x64)',
      subtitle: isFr.value
        ? 'Bundle portable + lanceur WebKitGTK / WebUI (0 Mo de JVM empaqueté par défaut).'
        : 'Portable archive + WebKitGTK / WebUI launcher (0 MB JVM bundled by default).',
      filename: linux.filename,
      url: linux.url,
      sizeLabel: linux.sizeLabel,
      requirements: 'x64 · glibc 2.39+ (Ubuntu 24.04+ / Debian 13+ / Arch / Fedora)',
    },
    {
      key: 'macos-arm64',
      title: 'macOS (Apple Silicon)',
      subtitle: isFr.value ? 'Archive .app (M1/M2/M3/M4)' : 'Apple Silicon .app bundle',
      filename: macArm.filename,
      url: macArm.url,
      sizeLabel: macArm.sizeLabel,
      requirements: isFr.value
        ? 'ARM64 · Non signé / non testé sur Mac réel'
        : 'ARM64 · Unsigned & untested on Apple hardware',
      untested: true,
    },
    {
      key: 'macos-x64',
      title: 'macOS (Intel)',
      subtitle: isFr.value ? 'Archive .app (Intel x64)' : 'Intel x64 .app bundle',
      filename: macX64.filename,
      url: macX64.url,
      sizeLabel: macX64.sizeLabel,
      requirements: isFr.value
        ? 'x64 · Non signé / non testé sur Mac réel'
        : 'x64 · Unsigned & untested on Apple hardware',
      untested: true,
    },
  ]
})

const recommendedCard = computed(() =>
  cards.value.find((card) => card.key === detectedPlatform.value) ?? null,
)

const dockerCommand = 'git clone https://github.com/loeuf237/animelab.git && cd animelab && docker compose up -d --build --wait'

async function copyText(text: string, target: 'docker' | 'unix' | 'win') {
  try {
    await navigator.clipboard.writeText(text)
    if (target === 'docker') {
      copiedDocker.value = true
      setTimeout(() => {
        copiedDocker.value = false
      }, 2200)
    } else {
      copiedSha.value = target
      setTimeout(() => {
        copiedSha.value = null
      }, 2200)
    }
  } catch {
    /* Clipboard API unavailable */
  }
}

function detectClientPlatform(): PlatformKey | null {
  const ua = navigator.userAgent || ''
  const plat = (navigator.platform || '').toLowerCase()
  if (/android/i.test(ua)) return 'android-full'
  if (/win/i.test(plat) || /windows/i.test(ua)) return 'windows'
  if (/mac/i.test(plat) || /macintosh|mac os x/i.test(ua)) return 'macos-arm64'
  if (/linux/i.test(plat) || /linux/i.test(ua)) return 'linux'
  return null
}

async function fetchLatestRelease() {
  liveStatus.value = 'loading'
  const controller = new AbortController()
  const timer = setTimeout(() => controller.abort(), 6000)
  try {
    const resp = await fetch('https://api.github.com/repos/loeuf237/animelab/releases/latest', {
      signal: controller.signal,
      headers: { Accept: 'application/vnd.github+json' },
    })
    if (!resp.ok) {
      liveStatus.value = 'static'
      return
    }
    const data = (await resp.json()) as GithubRelease
    if (!data?.tag_name || !Array.isArray(data.assets) || data.assets.length === 0) {
      liveStatus.value = 'static'
      return
    }
    releaseTag.value = data.tag_name
    releaseUrl.value = data.html_url || `https://github.com/loeuf237/animelab/releases/tag/${data.tag_name}`
    if (data.published_at) {
      publishedDate.value = data.published_at.slice(0, 10)
    }
    const map: Record<string, { name: string; url: string; size: number }> = {}
    for (const asset of data.assets) {
      map[asset.name] = {
        name: asset.name,
        url: asset.browser_download_url,
        size: asset.size,
      }
      if (asset.name === 'SHA256SUMS.txt') {
        shaUrl.value = asset.browser_download_url
      }
      if (asset.name === 'SHA256SUMS.txt.sig') {
        sigUrl.value = asset.browser_download_url
      }
    }
    liveAssets.value = map
    liveStatus.value = 'live'
  } catch {
    liveStatus.value = 'static'
  } finally {
    clearTimeout(timer)
  }
}

onMounted(() => {
  detectedPlatform.value = detectClientPlatform()
  void fetchLatestRelease()
})
</script>

<template>
  <div class="al-dl-wrap">
    <div class="al-dl-banner">
      <div class="al-dl-meta">
        <span class="al-dl-version">{{ releaseTag }}</span>
        <span class="al-dl-date">
          {{ isFr ? 'Publiée le' : 'Released' }} {{ publishedDate }}
        </span>
        <span class="al-dl-sync">
          <RefreshCw v-if="liveStatus === 'loading'" :size="14" class="al-spin" aria-hidden="true" />
          {{
            liveStatus === 'live'
              ? isFr
                ? 'Synchronisé avec GitHub Releases'
                : 'Live from GitHub Releases'
              : liveStatus === 'loading'
                ? isFr
                  ? 'Vérification GitHub…'
                  : 'Checking latest release…'
                : isFr
                  ? 'Version de référence vérifiée'
                  : 'Verified release mirror'
          }}
        </span>
      </div>
      <div class="al-dl-banner-links">
        <a :href="releaseUrl" target="_blank" rel="noopener noreferrer" class="al-inline-link">
          {{ isFr ? 'Voir sur GitHub' : 'GitHub Release' }}
          <ExternalLink :size="14" aria-hidden="true" />
        </a>
        <a :href="shaUrl" target="_blank" rel="noopener noreferrer" class="al-inline-link">
          <ShieldCheck :size="15" aria-hidden="true" />
          SHA256SUMS.txt
        </a>
        <a :href="sigUrl" target="_blank" rel="noopener noreferrer" class="al-inline-link">
          <ShieldCheck :size="15" aria-hidden="true" />
          Ed25519 .sig
        </a>
      </div>
    </div>

    <div v-if="recommendedCard" class="al-recommended">
      <div>
        <span class="al-rec-badge">
          {{ isFr ? 'Recommandé pour cet appareil' : 'Recommended for your device' }}
        </span>
        <h2>{{ recommendedCard.title }} — {{ recommendedCard.filename }}</h2>
        <p>{{ recommendedCard.subtitle }} · {{ recommendedCard.sizeLabel }}</p>
      </div>
      <a :href="recommendedCard.url" class="al-rec-btn">
        <Download :size="18" aria-hidden="true" />
        {{ isFr ? 'Télécharger' : 'Download' }} ({{ releaseTag }})
      </a>
    </div>

    <div class="al-dl-grid">
      <article
        v-for="card in cards"
        :key="card.key"
        class="al-dl-card"
        :class="{ highlighted: card.key === detectedPlatform }"
      >
        <div class="al-dl-card-head">
          <component
            :is="card.key.startsWith('android') ? Smartphone : Laptop"
            :size="22"
            class="al-dl-icon"
            aria-hidden="true"
          />
          <div>
            <h3>{{ card.title }}</h3>
            <span class="al-dl-size">{{ card.sizeLabel }}</span>
          </div>
          <span v-if="card.untested" class="al-warn-pill">
            <AlertTriangle :size="13" aria-hidden="true" />
            {{ isFr ? 'Non testé' : 'Untested' }}
          </span>
          <span v-else-if="card.badge" class="al-flavor-pill">
            {{ card.badge }}
          </span>
        </div>
        <p class="al-dl-sub">{{ card.subtitle }}</p>
        <p class="al-dl-req">{{ card.requirements }}</p>
        <code class="al-dl-file">{{ card.filename }}</code>
        <a :href="card.url" class="al-card-btn">
          <Download :size="16" aria-hidden="true" />
          {{ isFr ? 'Télécharger le paquet' : 'Download package' }}
        </a>
      </article>

      <article class="al-dl-card al-docker-card">
        <div class="al-dl-card-head">
          <Container :size="22" class="al-dl-icon" aria-hidden="true" />
          <div>
            <h3>Docker / Self-Hosted</h3>
            <span class="al-dl-size">{{ isFr ? 'Serveur & PWA' : 'Server & PWA' }}</span>
          </div>
        </div>
        <p class="al-dl-sub">
          {{
            isFr
              ? 'Déploiement conteneurisé avec mode mono ou multi-utilisateurs sur http://localhost:8080/app/.'
              : 'Containerized deployment with optional multi-user shared server on http://localhost:8080/app/.'
          }}
        </p>
        <div class="al-cmd-box">
          <code>docker compose up -d --build --wait</code>
          <button
            type="button"
            class="al-copy-btn"
            :aria-label="isFr ? 'Copier la commande Docker' : 'Copy Docker command'"
            @click="copyText(dockerCommand, 'docker')"
          >
            <Check v-if="copiedDocker" :size="15" />
            <Copy v-else :size="15" />
          </button>
        </div>
        <a
          :href="isFr ? '/fr/docs/guides/self-hosting' : '/docs/guides/self-hosting'"
          class="al-card-btn al-card-btn-secondary"
        >
          <Terminal :size="16" aria-hidden="true" />
          {{ isFr ? 'Guide Docker & Reverse Proxy' : 'Docker & Reverse Proxy Guide' }}
        </a>
      </article>
    </div>

    <details class="al-sha-details">
      <summary>
        <ShieldCheck :size="16" aria-hidden="true" />
        {{
          isFr
            ? 'Vérifier l’intégrité SHA-256 du fichier téléchargé'
            : 'Verify download integrity with SHA-256 checksums'
        }}
      </summary>
      <div class="al-sha-body">
        <p>
          {{
            isFr
              ? 'Téléchargez SHA256SUMS.txt dans le même dossier que votre archive et comparez l’empreinte :'
              : 'Download SHA256SUMS.txt alongside your package and verify the digest before extracting:'
          }}
        </p>
        <div class="al-cmd-box">
          <code>sha256sum -c SHA256SUMS.txt --ignore-missing</code>
          <button
            type="button"
            class="al-copy-btn"
            aria-label="Copy sha256sum command"
            @click="copyText('sha256sum -c SHA256SUMS.txt --ignore-missing', 'unix')"
          >
            <Check v-if="copiedSha === 'unix'" :size="15" />
            <Copy v-else :size="15" />
          </button>
        </div>
        <div class="al-cmd-box">
          <code>Get-FileHash .\AnimeLab-{{ releaseTag }}-Desktop-Windows-x64.zip -Algorithm SHA256</code>
          <button
            type="button"
            class="al-copy-btn"
            aria-label="Copy PowerShell Get-FileHash command"
            @click="copyText(`Get-FileHash .\\AnimeLab-${releaseTag}-Desktop-Windows-x64.zip -Algorithm SHA256`, 'win')"
          >
            <Check v-if="copiedSha === 'win'" :size="15" />
            <Copy v-else :size="15" />
          </button>
        </div>
        <p class="al-cert-note">
          {{
            isFr
              ? 'Certificat de signature Android officiel fixe (SHA-256) :'
              : 'Fixed official Android signing certificate (SHA-256):'
          }}
          <code>{{ ANDROID_CERT_SHA256 }}</code>
        </p>
      </div>
    </details>
  </div>
</template>

<style scoped>
.al-dl-wrap {
  margin: 1.5rem 0 2rem;
}

.al-dl-banner {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 14px 18px;
  border-radius: 14px;
  background: var(--vp-c-bg-soft);
  border: 1px solid var(--al-card-border);
  margin-bottom: 16px;
}

.al-dl-meta {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
}

.al-dl-version {
  font-weight: 800;
  font-size: 0.95rem;
  color: var(--vp-c-brand-1);
  background: var(--vp-c-brand-soft);
  padding: 3px 10px;
  border-radius: 999px;
}

.al-dl-date,
.al-dl-sync {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 0.86rem;
  color: var(--vp-c-text-2);
}

.al-spin {
  animation: spin 1s linear infinite;
}

@keyframes spin {
  to {
    transform: rotate(360deg);
  }
}

.al-dl-banner-links {
  display: flex;
  flex-wrap: wrap;
  gap: 14px;
}

.al-inline-link {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  font-size: 0.88rem;
  font-weight: 600;
  color: var(--vp-c-brand-1);
  text-decoration: none;
}

.al-inline-link:hover {
  text-decoration: underline;
}

.al-recommended {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  padding: 20px 22px;
  border-radius: 16px;
  background: linear-gradient(135deg, var(--vp-c-brand-soft), transparent 70%);
  border: 1.5px solid var(--vp-c-brand-1);
  margin-bottom: 18px;
}

.al-rec-badge {
  display: inline-block;
  font-size: 0.74rem;
  font-weight: 700;
  text-transform: uppercase;
  letter-spacing: 0.06em;
  color: var(--vp-c-brand-1);
  margin-bottom: 4px;
}

.al-recommended h2 {
  margin: 0 0 4px;
  border: 0;
  padding: 0;
  font-size: 1.15rem;
}

.al-recommended p {
  margin: 0;
  font-size: 0.9rem;
  color: var(--vp-c-text-2);
}

.al-rec-btn {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  padding: 10px 20px;
  border-radius: 999px;
  font-weight: 700;
  font-size: 0.94rem;
  text-decoration: none;
  background: var(--vp-c-brand-1);
  color: #071315;
}

:global(html:not(.dark)) .al-rec-btn {
  color: #ffffff;
}

.al-rec-btn:hover {
  background: var(--vp-c-brand-2);
}

.al-dl-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(260px, 1fr));
  gap: 14px;
}

.al-dl-card {
  display: flex;
  flex-direction: column;
  padding: 18px;
  border-radius: 16px;
  background: var(--vp-c-bg-soft);
  border: 1px solid var(--al-card-border);
}

.al-dl-card.highlighted {
  border-color: var(--vp-c-brand-1);
}

.al-dl-card-head {
  display: flex;
  align-items: flex-start;
  gap: 10px;
  margin-bottom: 10px;
}

.al-dl-icon {
  color: var(--vp-c-brand-1);
  margin-top: 2px;
  flex-shrink: 0;
}

.al-dl-card-head h3 {
  margin: 0;
  font-size: 1.05rem;
  line-height: 1.25;
}

.al-dl-size {
  font-size: 0.8rem;
  color: var(--vp-c-text-2);
}

.al-warn-pill {
  margin-left: auto;
  display: inline-flex;
  align-items: center;
  gap: 4px;
  font-size: 0.72rem;
  font-weight: 700;
  padding: 2px 8px;
  border-radius: 999px;
  background: rgba(245, 158, 11, 0.16);
  color: #f59e0b;
}

.al-flavor-pill {
  margin-left: auto;
  display: inline-flex;
  align-items: center;
  font-size: 0.72rem;
  font-weight: 700;
  padding: 2px 8px;
  border-radius: 999px;
  background: var(--vp-c-brand-soft);
  color: var(--vp-c-brand-1);
}

.al-cert-note {
  margin-top: 10px !important;
  font-size: 0.82rem !important;
  word-break: break-all;
}

.al-dl-sub {
  margin: 0 0 6px;
  font-size: 0.9rem;
  color: var(--vp-c-text-1);
  line-height: 1.5;
}

.al-dl-req {
  margin: 0 0 10px;
  font-size: 0.8rem;
  color: var(--vp-c-text-2);
}

.al-dl-file {
  display: block;
  margin: auto 0 12px;
  padding: 6px 10px;
  border-radius: 8px;
  font-size: 0.75rem;
  line-height: 1.4;
  background: var(--vp-c-bg);
  border: 1px solid var(--al-card-border);
  overflow-wrap: anywhere;
  white-space: normal;
}

.al-card-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 7px;
  padding: 9px 14px;
  border-radius: 10px;
  font-size: 0.88rem;
  font-weight: 600;
  text-decoration: none;
  background: var(--vp-c-brand-1);
  color: #071315;
}

:global(html:not(.dark)) .al-card-btn {
  color: #ffffff;
}

.al-card-btn:hover {
  background: var(--vp-c-brand-2);
}

.al-card-btn-secondary {
  background: var(--vp-c-bg);
  color: var(--vp-c-text-1) !important;
  border: 1px solid var(--al-card-border);
}

.al-card-btn-secondary:hover {
  border-color: var(--vp-c-brand-1);
  background: var(--vp-c-bg-elv);
}

.al-cmd-box {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 7px 10px;
  border-radius: 8px;
  background: var(--vp-c-bg);
  border: 1px solid var(--al-card-border);
  margin: auto 0 10px;
}

.al-cmd-box code {
  font-size: 0.78rem;
  overflow-x: auto;
  white-space: nowrap;
  background: none;
  padding: 0;
}

.al-copy-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  padding: 4px 6px;
  border-radius: 6px;
  border: 1px solid var(--al-card-border);
  color: var(--vp-c-text-2);
  background: var(--vp-c-bg-soft);
  cursor: pointer;
}

.al-copy-btn:hover {
  color: var(--vp-c-brand-1);
  border-color: var(--vp-c-brand-1);
}

.al-sha-details {
  margin-top: 16px;
  padding: 14px 18px;
  border-radius: 14px;
  background: var(--vp-c-bg-soft);
  border: 1px solid var(--al-card-border);
}

.al-sha-details summary {
  display: flex;
  align-items: center;
  gap: 8px;
  font-weight: 600;
  font-size: 0.92rem;
  cursor: pointer;
  color: var(--vp-c-text-1);
}

.al-sha-body {
  margin-top: 12px;
}

.al-sha-body p {
  font-size: 0.88rem;
  color: var(--vp-c-text-2);
  margin: 0 0 10px;
}
</style>
