import { defineConfig, type HeadConfig, type TransformContext } from 'vitepress'

const SITE_URL = (process.env.SITE_URL || 'https://getanimelab.pages.dev').replace(/\/+$/, '')

const TELEGRAM_SVG =
  '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M12 2C6.48 2 2 6.48 2 12s4.48 10 10 10 10-4.48 10-10S17.52 2 12 2zm4.64 6.8c-.15 1.58-.8 5.42-1.13 7.19-.14.75-.42 1-.68 1.03-.58.05-1.02-.38-1.58-.75-.88-.58-1.38-.94-2.23-1.5-.99-.65-.35-1.01.22-1.59.15-.15 2.71-2.48 2.76-2.69.01-.03.01-.14-.07-.2-.08-.06-.19-.04-.27-.02-.12.02-1.96 1.25-5.54 3.69-.52.36-1 .53-1.42.52-.47-.01-1.37-.26-2.03-.48-.82-.27-1.47-.42-1.42-.88.03-.24.35-.49.96-.75 3.78-1.65 6.31-2.74 7.58-3.27 3.61-1.51 4.35-1.77 4.84-1.78.11 0 .35.03.5.16.13.1.17.24.18.34.02.07.03.24.02.38z"/></svg>'

function toCleanRoute(relativePath: string): string {
  const normalized = relativePath.replace(/\\/g, '/')
  if (normalized === 'index.md') return '/'
  if (normalized === 'fr/index.md') return '/fr/'
  if (normalized.endsWith('/index.md')) {
    return '/' + normalized.slice(0, -'index.md'.length)
  }
  if (normalized.endsWith('.md')) {
    return '/' + normalized.slice(0, -'.md'.length)
  }
  return '/' + normalized
}

function getLocalePair(pagePath: string): { isFr: boolean; enPath: string; frPath: string } {
  if (pagePath === '/fr/' || pagePath === '/fr') {
    return { isFr: true, enPath: '/', frPath: '/fr/' }
  }
  if (pagePath.startsWith('/fr/')) {
    const rest = pagePath.slice('/fr'.length)
    return { isFr: true, enPath: rest || '/', frPath: pagePath }
  }
  const frPath = pagePath === '/' ? '/fr/' : `/fr${pagePath}`
  return { isFr: false, enPath: pagePath, frPath }
}

function buildSoftwareJsonLd(isFr: boolean, canonicalUrl: string): string {
  const payload = {
    '@context': 'https://schema.org',
    '@type': 'SoftwareApplication',
    name: 'AnimeLab',
    applicationCategory: 'MultimediaApplication',
    operatingSystem: 'Android, Windows, Linux, macOS, Docker',
    softwareVersion: '2.0.0',
    license: 'https://www.gnu.org/licenses/gpl-3.0.en.html',
    isAccessibleForFree: true,
    inLanguage: isFr ? 'fr-FR' : 'en-US',
    url: canonicalUrl,
    downloadUrl: `${SITE_URL}${isFr ? '/fr/download' : '/download'}`,
    codeRepository: 'https://github.com/loeuf237/animelab',
    screenshot: `${SITE_URL}/showcase/home-dashboard.png`,
    description: isFr
      ? 'Application libre et open-source (GPL-3.0) multi-plateforme pour découvrir, regarder, télécharger et organiser vos animés sur Android, ordinateur et serveur auto-hébergé.'
      : 'Free, open-source (GPL-3.0) cross-platform application for discovering, watching, downloading, and organizing anime across Android, desktop, and self-hosted Docker.',
    offers: {
      '@type': 'Offer',
      price: '0',
      priceCurrency: 'USD',
    },
    author: {
      '@type': 'Organization',
      name: 'AnimeLab Contributors',
      url: 'https://github.com/loeuf237/animelab',
    },
  }
  return JSON.stringify(payload)
}

function buildFaqJsonLd(isFr: boolean, canonicalUrl: string): string {
  const items = isFr
    ? [
        {
          q: 'AnimeLab héberge-t-il des vidéos ou des animés ?',
          a: 'Non. AnimeLab est un lecteur multimédia et gestionnaire de bibliothèque open-source (GPL-3.0) qui n’héberge, ne distribue ni ne fournit aucun contenu vidéo.',
        },
        {
          q: 'AnimeLab est-il gratuit et open-source ?',
          a: 'Oui. L’intégralité du code source et des binaires publiés sur GitHub Releases est gratuite, sans publicité et placée sous licence GPL-3.0-only.',
        },
        {
          q: 'Faut-il un serveur PC pour utiliser l’application Android ?',
          a: 'Non. L’APK Android ARM64 embarque son propre moteur Python 3.15 / FastAPI et FFmpeg pour fonctionner en totale autonomie hors ligne, ou peut se connecter à un serveur Docker auto-hébergé.',
        },
        {
          q: 'Quelles extensions et sources sont prises en charge ?',
          a: 'Le cœur d’AnimeLab est découplé et ne distribue aucun contenu. Vous pouvez connecter des dépôts compatibles Aniyomi/Anikku/Animiru ainsi que des extensions JavaScript/TypeScript Seanime.',
        },
      ]
    : [
        {
          q: 'Does AnimeLab host any anime or video files?',
          a: 'No. AnimeLab is a free, open-source (GPL-3.0) media manager and video player. It does not host, distribute, or maintain affiliation with any third-party content providers.',
        },
        {
          q: 'Is AnimeLab free and open source?',
          a: 'Yes. AnimeLab is completely free, ad-free, and licensed under GPL-3.0-only with public source code and SHA-256 / Ed25519 verified releases on GitHub.',
        },
        {
          q: 'Does the Android app require a desktop server?',
          a: 'No. The Android ARM64 APK is completely self-contained with an embedded Python 3.15 / FastAPI engine and FFmpeg, though you can also self-host AnimeLab via Docker.',
        },
        {
          q: 'Which extension ecosystems are supported?',
          a: 'AnimeLab ships with a decoupled core and hosts no media. You can connect Aniyomi/Anikku/Animiru repositories and Seanime JavaScript/TypeScript extensions.',
        },
      ]

  return JSON.stringify({
    '@context': 'https://schema.org',
    '@type': 'FAQPage',
    url: canonicalUrl,
    mainEntity: items.map((entry) => ({
      '@type': 'Question',
      name: entry.q,
      acceptedAnswer: {
        '@type': 'Answer',
        text: entry.a,
      },
    })),
  })
}

export default defineConfig({
  title: 'AnimeLab',
  description:
    'Free, open-source cross-platform application for discovering, watching, downloading, and organizing anime on Android, Desktop, and Docker.',
  cleanUrls: true,
  srcExclude: ['README.md'],
  lastUpdated: true,
  appearance: 'dark',
  sitemap: {
    hostname: SITE_URL,
  },

  head: [
    ['link', { rel: 'icon', type: 'image/svg+xml', href: '/favicon.svg' }],
    ['link', { rel: 'icon', type: 'image/x-icon', href: '/favicon.ico' }],
    ['link', { rel: 'apple-touch-icon', sizes: '180x180', href: '/img/apple-touch-icon.png' }],
    ['link', { rel: 'manifest', href: '/site.webmanifest' }],
    ['meta', { name: 'theme-color', content: '#0b1517' }],
    ['meta', { name: 'author', content: 'AnimeLab Contributors' }],
    ['meta', { name: 'google-site-verification', content: 'B-Q3CGlDrsOiocDAQeD18AaJHg97Go94yOQuXGnvwGQ' }],
    [
      'meta',
      {
        name: 'keywords',
        content:
          'AnimeLab, anime app, open source anime player, Android anime APK, Aniyomi, Seanime, Docker anime self-hosted, Auto-DL, FastAPI, Vue 3',
      },
    ],
  ],

  transformHead(context: TransformContext): HeadConfig[] {
    const pagePath = toCleanRoute(context.pageData.relativePath)
    const { isFr, enPath, frPath } = getLocalePair(pagePath)
    const canonicalUrl = `${SITE_URL}${pagePath}`
    const enUrl = `${SITE_URL}${enPath}`
    const frUrl = `${SITE_URL}${frPath}`

    const rawTitle = context.pageData.title?.trim()
    const fullTitle = rawTitle && rawTitle !== 'AnimeLab' ? `${rawTitle} | AnimeLab` : 'AnimeLab'
    const description =
      (context.pageData.description || context.description || '').trim() ||
      (isFr
        ? 'Application libre et open-source (GPL-3.0) pour regarder, télécharger et organiser vos animés sur Android, ordinateur et Docker.'
        : 'Free, open-source (GPL-3.0) application for watching, downloading, and organizing anime on Android, Desktop, and Docker.')

    const ogImage = `${SITE_URL}/og-image.png`
    const head: HeadConfig[] = [
      ['link', { rel: 'canonical', href: canonicalUrl }],
      ['link', { rel: 'alternate', hreflang: 'en', href: enUrl }],
      ['link', { rel: 'alternate', hreflang: 'fr', href: frUrl }],
      ['link', { rel: 'alternate', hreflang: 'x-default', href: enUrl }],
      ['meta', { property: 'og:type', content: 'website' }],
      ['meta', { property: 'og:site_name', content: 'AnimeLab' }],
      ['meta', { property: 'og:title', content: fullTitle }],
      ['meta', { property: 'og:description', content: description }],
      ['meta', { property: 'og:url', content: canonicalUrl }],
      ['meta', { property: 'og:image', content: ogImage }],
      ['meta', { property: 'og:image:width', content: '1200' }],
      ['meta', { property: 'og:image:height', content: '630' }],
      ['meta', { property: 'og:image:alt', content: 'AnimeLab cross-platform anime application preview' }],
      ['meta', { property: 'og:locale', content: isFr ? 'fr_FR' : 'en_US' }],
      ['meta', { property: 'og:locale:alternate', content: isFr ? 'en_US' : 'fr_FR' }],
      ['meta', { name: 'twitter:card', content: 'summary_large_image' }],
      ['meta', { name: 'twitter:title', content: fullTitle }],
      ['meta', { name: 'twitter:description', content: description }],
      ['meta', { name: 'twitter:image', content: ogImage }],
    ]

    if (['/', '/fr/', '/download', '/fr/download'].includes(pagePath)) {
      head.push(['script', { type: 'application/ld+json' }, buildSoftwareJsonLd(isFr, canonicalUrl)])
    }
    if (['/docs/faq', '/fr/docs/faq'].includes(pagePath)) {
      head.push(['script', { type: 'application/ld+json' }, buildFaqJsonLd(isFr, canonicalUrl)])
    }

    return head
  },

  locales: {
    root: {
      label: 'English',
      lang: 'en-US',
      themeConfig: {
        nav: [
          {
            text: 'Get v2.0.0',
            items: [
              { text: 'Download', link: '/download' },
              { text: 'Changelogs', link: '/changelogs' },
              { text: 'GitHub Releases', link: 'https://github.com/loeuf237/animelab/releases' },
            ],
          },
          { text: 'Open Demo', link: '/demo' },
          { text: 'Docs', link: '/docs/guides/getting-started', activeMatch: '/docs/' },
          { text: 'News', link: '/changelogs' },
        ],
        sidebar: {
          '/docs/': [
            {
              text: 'Getting Started',
              items: [
                { text: 'Overview & First Run', link: '/docs/guides/getting-started' },
                { text: 'Open Demo (CC-BY)', link: '/demo' },
                { text: 'Download AnimeLab', link: '/download' },
                { text: 'Why AnimeLab?', link: '/docs/why-animelab' },
                { text: 'Privacy & Security', link: '/docs/privacy-and-security' },
                { text: 'FAQ', link: '/docs/faq' },
              ],
            },
            {
              text: 'Platforms',
              items: [
                { text: 'Android Standalone App', link: '/docs/guides/android' },
                { text: 'Desktop (Windows / Linux / macOS)', link: '/docs/guides/desktop' },
                { text: 'Self-Hosting (Docker & PWA)', link: '/docs/guides/self-hosting' },
              ],
            },
            {
              text: 'Sources & Migration',
              items: [
                { text: 'Coming from Aniyomi / Seanime', link: '/docs/guides/migrating' },
                { text: 'Extensions & Verification', link: '/docs/guides/extensions' },
                { text: 'Changelogs', link: '/changelogs' },
                { text: 'Credits & Founding Testers', link: '/credits' },
              ],
            },
          ],
        },
        editLink: {
          pattern: 'https://github.com/loeuf237/animelab/edit/main/website/:path',
          text: 'Suggest changes to this page',
        },
        footer: {
          message:
            'Open-source GPL-3.0 Licensed · <a href="/docs/faq">FAQ & Disclaimer</a> · <a href="/credits">Credits</a> · <a href="https://discord.gg/uSDV9xkV5R" target="_blank" rel="noopener noreferrer">Discord</a> · <a href="https://github.com/loeuf237/animelab/discussions" target="_blank" rel="noopener noreferrer">GitHub Discussions</a>',
          copyright: 'Copyright © 2026 AnimeLab Contributors',
        },
      },
    },
    fr: {
      label: 'Français',
      lang: 'fr-FR',
      link: '/fr/',
      description:
        'Application libre et open-source (GPL-3.0) multi-plateforme pour découvrir, regarder, télécharger et organiser vos animés sur Android, ordinateur et Docker.',
      themeConfig: {
        nav: [
          {
            text: 'Obtenir v2.0.0',
            items: [
              { text: 'Télécharger', link: '/fr/download' },
              { text: 'Notes de versions', link: '/fr/changelogs' },
              { text: 'Releases GitHub', link: 'https://github.com/loeuf237/animelab/releases' },
            ],
          },
          { text: 'Démo libre', link: '/fr/demo' },
          { text: 'Docs', link: '/fr/docs/guides/getting-started', activeMatch: '/fr/docs/' },
          { text: 'Nouveautés', link: '/fr/changelogs' },
        ],
        sidebar: {
          '/fr/docs/': [
            {
              text: 'Bien démarrer',
              items: [
                { text: 'Prise en main & configuration', link: '/fr/docs/guides/getting-started' },
                { text: 'Démo libre (CC-BY)', link: '/fr/demo' },
                { text: 'Télécharger AnimeLab', link: '/fr/download' },
                { text: 'Pourquoi AnimeLab ?', link: '/fr/docs/why-animelab' },
                { text: 'Vie privée & Sécurité', link: '/fr/docs/privacy-and-security' },
                { text: 'Questions fréquentes (FAQ)', link: '/fr/docs/faq' },
              ],
            },
            {
              text: 'Plateformes',
              items: [
                { text: 'Application Android autonome', link: '/fr/docs/guides/android' },
                { text: 'Ordinateur (Windows / Linux / macOS)', link: '/fr/docs/guides/desktop' },
                { text: 'Auto-hébergement (Docker & PWA)', link: '/fr/docs/guides/self-hosting' },
              ],
            },
            {
              text: 'Sources & Migration',
              items: [
                { text: 'Venir d’Aniyomi / Seanime', link: '/fr/docs/guides/migrating' },
                { text: 'Extensions & Vérification', link: '/fr/docs/guides/extensions' },
                { text: 'Notes de versions', link: '/fr/changelogs' },
                { text: 'Crédits & Founding Testers', link: '/fr/credits' },
              ],
            },
          ],
        },
        docFooter: {
          prev: 'Page précédente',
          next: 'Page suivante',
        },
        outline: {
          label: 'Sur cette page',
        },
        lastUpdated: {
          text: 'Mis à jour le',
        },
        darkModeSwitchLabel: 'Apparence',
        lightModeSwitchTitle: 'Passer au thème clair',
        darkModeSwitchTitle: 'Passer au thème sombre',
        sidebarMenuLabel: 'Menu',
        returnToTopLabel: 'Haut de page',
        langMenuLabel: 'Changer de langue',
        editLink: {
          pattern: 'https://github.com/loeuf237/animelab/edit/main/website/:path',
          text: 'Proposer une modification',
        },
        footer: {
          message:
            'Logiciel libre sous licence GPL-3.0 · <a href="/fr/docs/faq">FAQ & Mentions</a> · <a href="/fr/credits">Crédits</a> · <a href="https://discord.gg/uSDV9xkV5R" target="_blank" rel="noopener noreferrer">Discord</a> · <a href="https://github.com/loeuf237/animelab/discussions" target="_blank" rel="noopener noreferrer">Discussions GitHub</a>',
          copyright: 'Copyright © 2026 Contributeurs AnimeLab',
        },
      },
    },
  },

  themeConfig: {
    logo: '/img/icon-192.png',
    siteTitle: 'AnimeLab',
    search: {
      provider: 'local',
      options: {
        locales: {
          fr: {
            translations: {
              button: {
                buttonText: 'Rechercher',
                buttonAriaLabel: 'Rechercher dans la documentation',
              },
              modal: {
                displayDetails: 'Afficher la liste détaillée',
                resetButtonTitle: 'Effacer la recherche',
                backButtonTitle: 'Fermer la recherche',
                noResultsText: 'Aucun résultat trouvé pour',
                footer: {
                  selectText: 'Sélectionner',
                  navigateText: 'Naviguer',
                  closeText: 'Fermer',
                },
              },
            },
          },
        },
      },
    },
    socialLinks: [
      { icon: 'github', link: 'https://github.com/loeuf237/animelab' },
      {
        icon: 'discord',
        link: 'https://discord.gg/uSDV9xkV5R',
        ariaLabel: 'Discord Community Server',
      },
      {
        icon: { svg: TELEGRAM_SVG },
        link: 'https://t.me/AnimeLabGroup',
        ariaLabel: 'Telegram Community Group',
      },
    ],
  },
})
