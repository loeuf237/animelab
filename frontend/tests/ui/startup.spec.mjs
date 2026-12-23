import { test, expect } from '@playwright/test'
import { mkdir } from 'node:fs/promises'
import { mockApp } from './fixtures.mjs'
await mkdir('/tmp/animelab-onboarding', { recursive: true })

async function installation(
  page,
  { android = false, completed = false, update = 'current', lang = 'fr' } = {},
) {
  const requests = await mockApp(page, { lang })
  const state = {
    preferences: {
      onboardingCompleted: completed,
      theme: 'dark',
      palette: 'teal',
      checkUpdates: true,
      updateChannel: 'beta',
    },
    currentVersion: '0.1.6-beta.3',
    runtime: android ? 'android' : 'web',
    os: android ? 'android' : 'linux',
    architecture: 'arm64',
    storageEditable: false,
    downloadDirectory: '/downloads/AnimeLab',
    native: android
      ? {
          android: true,
          apiLevel: 33,
          mode: 'downloads',
          authorized: true,
          destination: 'Downloads/AnimeLab',
          selectionPending: false,
          storageChosen: false,
          notificationsGranted: false,
          installAppsGranted: false,
          batteryUnrestricted: false,
          error: null,
        }
      : null,
  }
  await page.route('**/api/app/startup', (route) => route.fulfill({ json: state }))
  await page.route('**/api/app/preferences', (route) => {
    const changes = route.request().postDataJSON()
    requests.push({ path: '/api/app/preferences', body: changes })
    Object.assign(state.preferences, changes)
    return route.fulfill({ json: state.preferences })
  })
  await page.route('**/api/app/updates', (route) =>
    route.fulfill({
      json: {
        status: update,
        currentVersion: state.currentVersion,
        channel: 'beta',
        release:
          update === 'available'
            ? {
                version: '0.1.7-beta.1',
                notes: '# Changes\n- Offline improvements\n<script>window.injected = true</script>',
                url: 'https://github.com/loeuf237/animelab/releases/tag/v0.1.7-beta.1',
                assets: [
                  {
                    name: 'AnimeLab-Android-arm64.apk',
                    label: 'Android',
                    url: 'https://github.com/loeuf237/animelab/releases/download/v0.1.7-beta.1/AnimeLab.apk',
                    size: 120,
                  },
                ],
              }
            : null,
      },
    }),
  )
  await page.route('**/api/system/android/storage', (route) => {
    const action = route.request().postDataJSON()?.action
    if (action === 'choose_directory') state.native.selectionPending = true
    if (action === 'use_downloads') {
      state.native.storageChosen = true
      state.native.selectionPending = false
    }
    if (action === 'notifications') state.native.notificationsGranted = true
    if (action === 'install_apps') state.native.installAppsGranted = true
    if (action === 'battery') state.native.batteryUnrestricted = true
    if (action) requests.push({ path: '/api/system/android/storage', body: { action } })
    return route.fulfill({ json: state.native })
  })
  return { state, requests }
}

for (const width of [320, 390, 1440]) {
  test(`first run follows appearance, folder, permissions and library at ${width}px`, async ({
    page,
  }) => {
    await page.setViewportSize({ width, height: 850 })
    const { state, requests } = await installation(page, { android: true })
    await page.goto('/app/')
    await expect(page.getByRole('heading', { name: 'Bienvenue !' })).toBeVisible()
    if (width === 390)
      await page.screenshot({ path: '/tmp/animelab-onboarding/theme-teal-390.png' })
    await page.getByRole('button', { name: 'Ambre', exact: true }).click()
    await expect(page.locator('html')).toHaveAttribute('data-palette', 'ember')
    await mkdir('/tmp/animelab-onboarding', { recursive: true })
    await page.screenshot({ path: `/tmp/animelab-onboarding/theme-${width}.png` })
    await page.getByRole('button', { name: 'Suivant', exact: true }).click()
    await expect(page.getByRole('button', { name: 'Suivant', exact: true })).toBeDisabled()
    await page.getByRole('button', { name: 'Sélectionner un dossier', exact: true }).click()
    await expect(page.getByRole('button', { name: 'Suivant', exact: true })).toBeDisabled()
    state.native.selectionPending = false // User cancels the system picker.
    await expect(
      page.getByRole('button', { name: 'Utiliser Downloads/AnimeLab', exact: true }),
    ).toBeEnabled()
    await page.getByRole('button', { name: 'Utiliser Downloads/AnimeLab', exact: true }).click()
    await page.getByRole('button', { name: 'Suivant', exact: true }).click()
    await expect(
      page.getByText('Ces autorisations sont facultatives.', { exact: false }),
    ).toBeVisible()
    await page.screenshot({ path: `/tmp/animelab-onboarding/permissions-${width}.png` })
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true)
    expect(
      requests.filter(
        (r) =>
          r.path === '/api/system/android/storage' &&
          ['notifications', 'battery', 'install_apps'].includes(r.body?.action),
      ),
    ).toHaveLength(0)
    await page.getByRole('button', { name: 'Commencer', exact: true }).click()
    await expect(page).toHaveURL(/\/library$/)
    expect(state.preferences.onboardingCompleted).toBe(true)
    expect(state.preferences.palette).toBe('ember')
    await page.reload()
    await expect(page.getByRole('heading', { name: 'Bibliothèque', exact: true })).toBeVisible()
    await expect(page.getByRole('heading', { name: 'Bienvenue !' })).toHaveCount(0)
  })
}

test('new version appears before setup without downloading a binary automatically', async ({
  page,
}) => {
  const binaries = []
  page.on('request', (request) => {
    if (request.url().endsWith('.apk')) binaries.push(request.url())
  })
  await installation(page, { update: 'available', android: true, lang: 'en' })
  await page.goto('/app/')
  await expect(page.getByRole('heading', { name: 'New version available!' })).toBeVisible()
  await expect(page.getByRole('link', { name: 'Download', exact: true })).toHaveAttribute(
    'href',
    /AnimeLab\.apk$/,
  )
  expect(await page.evaluate(() => window.injected)).toBeUndefined()
  expect(binaries).toHaveLength(0)
  await page.screenshot({ path: '/tmp/animelab-onboarding/update-en.png' })
  await page.getByRole('button', { name: 'Not now', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Welcome!' })).toBeVisible()
})

test('offline update checks do not block setup and remote browsers cannot change server storage', async ({
  page,
}) => {
  const { requests } = await installation(page, { update: 'offline' })
  await page.goto('/app/')
  await expect(
    page.getByText('Vérification des mises à jour indisponible.', { exact: false }),
  ).toBeVisible()
  await page.getByRole('button', { name: 'Suivant', exact: true }).click()
  await expect(
    page.getByText('Le stockage est géré par le serveur.', { exact: false }),
  ).toBeVisible()
  await page.getByRole('button', { name: 'Utiliser le dossier du serveur' }).click()
  await page.getByRole('button', { name: 'Commencer', exact: true }).click()
  await expect(page).toHaveURL(/\/library$/)
  expect(requests.filter((r) => r.path === '/api/app/directory')).toHaveLength(0)
})

test('permission buttons invoke the actual native actions only on explicit clicks', async ({
  page,
}) => {
  const { requests } = await installation(page, { android: true })
  await page.goto('/app/')
  await page.getByRole('button', { name: 'Suivant', exact: true }).click()
  await page.getByRole('button', { name: 'Utiliser Downloads/AnimeLab', exact: true }).click()
  await page.getByRole('button', { name: 'Suivant', exact: true }).click()
  await expect(page.getByText('Installation des extensions')).toHaveCount(0)
  await page.getByRole('button', { name: 'Autoriser', exact: true }).first().click()
  await page.getByRole('button', { name: 'Autoriser', exact: true }).first().click()
  expect(
    requests
      .filter((r) => ['install_apps', 'notifications', 'battery'].includes(r.body?.action))
      .map((r) => r.body.action),
  ).toEqual(['notifications', 'battery'])
})

test('system theme follows OS changes and preserves an explicit override', async ({ page }) => {
  await installation(page)
  await page.emulateMedia({ colorScheme: 'dark' })
  await page.goto('/app/')
  await page.getByRole('button', { name: 'Système', exact: true }).click()
  await page.emulateMedia({ colorScheme: 'light' })
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'light')
  await page.getByRole('button', { name: 'Sombre', exact: true }).click()
  await page.emulateMedia({ colorScheme: 'dark' })
  await page.emulateMedia({ colorScheme: 'light' })
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark')
})

test('an installed update is acknowledged once without resetting setup', async ({ page }) => {
  const { state } = await installation(page, { completed: true })
  state.preferences.lastSeenVersion = '0.1.6-beta.2'
  await page.goto('/app/library')
  await expect(page.getByRole('heading', { name: 'Version 0.1.6-beta.3 installée' })).toBeVisible()
  await page.getByRole('button', { name: 'Continuer', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Bibliothèque', exact: true })).toBeVisible()
  await page.reload()
  await expect(page.getByRole('heading', { name: 'Bibliothèque', exact: true })).toBeVisible()
  await expect(page.getByRole('heading', { name: /installée$/ })).toHaveCount(0)
})

test('returning users enter immediately without waiting on update checks', async ({ page }) => {
  await installation(page, { completed: true })
  let releaseUpdateCheck
  const updateRequested = new Promise((resolve) => {
    releaseUpdateCheck = resolve
  })
  await page.route('**/api/app/updates', async (route) => {
    releaseUpdateCheck()
    await new Promise((resolve) => setTimeout(resolve, 600))
    return route.fulfill({
      json: {
        status: 'available',
        currentVersion: '0.1.6-beta.3',
        channel: 'beta',
        release: {
          version: '0.1.7-beta.1',
          notes: '# Changes\n- Faster startup',
          url: 'https://github.com/loeuf237/animelab/releases/tag/v0.1.7-beta.1',
          assets: [
            {
              name: 'AnimeLab-Linux-x64.tar.gz',
              label: 'Linux',
              url: 'https://github.com/loeuf237/animelab/releases/download/v0.1.7-beta.1/AnimeLab.tar.gz',
              size: 120,
            },
          ],
        },
      },
    })
  })

  await page.goto('/app/library')
  await expect(page.getByRole('heading', { name: 'Bibliothèque', exact: true })).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Nouvelle version disponible !' })).toHaveCount(0)

  await updateRequested
  const updateNotifBtn = page
    .locator('.notification-region')
    .getByRole('button', { name: 'Mettre à jour', exact: true })
  await expect(updateNotifBtn).toBeVisible()
  await updateNotifBtn.click()
  await expect(page.getByRole('heading', { name: 'Nouvelle version disponible !' })).toBeVisible()
})

test('a failed preferences save keeps setup open and reports the error', async ({ page }) => {
  const { state } = await installation(page)
  await page.route('**/api/app/preferences', (route) =>
    route.fulfill({ status: 503, json: { error: 'Temporary storage failure' } }),
  )
  await page.goto('/app/')
  await page.getByRole('button', { name: 'Suivant', exact: true }).click()
  await page.getByRole('button', { name: 'Utiliser le dossier du serveur' }).click()
  await page.getByRole('button', { name: 'Commencer', exact: true }).click()
  await expect(page.getByRole('alert')).toContainText('Temporary storage failure')
  expect(state.preferences.onboardingCompleted).toBe(false)
  await expect(page.getByRole('button', { name: 'Commencer', exact: true })).toBeEnabled()
})

test('a desktop folder is saved only after a successful validation', async ({ page }) => {
  const { state } = await installation(page)
  state.runtime = 'desktop'
  state.storageEditable = true
  const saved = []
  await page.route('**/api/app/directory', (route) => {
    saved.push(route.request().postDataJSON().path)
    return route.fulfill({ json: { downloadDirectory: saved.at(-1) } })
  })
  await page.goto('/app/')
  await page.getByRole('button', { name: 'Suivant', exact: true }).click()
  await page
    .getByRole('textbox', { name: 'Dossier des téléchargements' })
    .fill('/home/test/Videos/AnimeLab')
  await expect(page.getByRole('button', { name: 'Commencer', exact: true })).toBeDisabled()
  await page.getByRole('button', { name: 'Utiliser ce dossier', exact: true }).click()
  expect(saved).toEqual(['/home/test/Videos/AnimeLab'])
  await expect(page.getByRole('button', { name: 'Commencer', exact: true })).toBeEnabled()
})

for (const width of [320, 1440]) {
  test(`Telegram group invitation appears in onboarding and Settings About at ${width}px`, async ({
    page,
  }) => {
    await page.setViewportSize({ width, height: 850 })
    const { state } = await installation(page, { lang: 'fr' })
    await page.goto('/app/')
    await page.getByRole('button', { name: 'Suivant', exact: true }).click()
    await page.getByRole('button', { name: 'Utiliser le dossier du serveur' }).click()

    const onboardingLink = page.locator('a[href="https://t.me/AnimeLabGroup"]')
    await expect(onboardingLink).toBeVisible()
    await expect(onboardingLink).toHaveAttribute('target', '_blank')
    await expect(onboardingLink).toHaveAttribute('rel', 'noopener noreferrer')
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1)).toBe(
      true,
    )

    // Onboarding remains non-blocking: clicking Get started completes setup directly.
    await page.getByRole('button', { name: 'Commencer', exact: true }).click()
    await expect(page).toHaveURL(/\/library$/)
    expect(state.preferences.onboardingCompleted).toBe(true)

    await page.goto('/app/settings?tab=about')
    const aboutLink = page.locator('a[href="https://t.me/AnimeLabGroup"]')
    await expect(aboutLink).toBeVisible()
    await expect(aboutLink).toHaveAttribute('target', '_blank')
    await expect(aboutLink).toHaveAttribute('rel', 'noopener noreferrer')
    await expect(page.getByText('0.1.6-beta.3', { exact: true })).toBeVisible()
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1)).toBe(
      true,
    )
  })
}

test('English Settings About section shows translated labels and Telegram link', async ({
  page,
}) => {
  await page.setViewportSize({ width: 1440, height: 900 })
  await installation(page, { completed: true, lang: 'en' })
  await page.goto('/app/settings')
  await page.locator('.settings-nav-tab', { hasText: 'About' }).click()
  await expect(page.getByRole('heading', { name: 'About AnimeLab' })).toBeVisible()
  const tgLink = page.getByRole('link', { name: 'Join the Telegram group' })
  await expect(tgLink).toBeVisible()
  await expect(tgLink).toHaveAttribute('href', 'https://t.me/AnimeLabGroup')
})

test('android progressive shell renders immediately while engine starts in background', async ({
  page,
}) => {
  const { requests } = await installation(page, { android: true, completed: true })
  await page.addInitScript(() => {
    window.__mockEngineState = { ready: false, fullyReady: false, error: null }
    window.AnimeLabAndroid = {
      getEngineState: () => JSON.stringify(window.__mockEngineState),
      getPlatformInfo: () =>
        JSON.stringify({ os: 'android', runtime: 'android', sdk: 34, edgeToEdge: true }),
      syncSystemBars: () => {},
      haptic: () => {},
      setKeepScreenOn: () => {},
    }
  })

  await page.goto('/app/library')
  await expect(page.getByText('Démarrage du moteur…', { exact: true })).toBeVisible()
  await expect(
    page.getByText('Le moteur local démarre en arrière-plan…', { exact: true }),
  ).toBeVisible()
  await expect(page.getByRole('button', { name: 'Continuer sans vérifier' })).toHaveCount(0)
  expect(
    requests.filter((r) => r.path === '/api/app/startup' || r.path.startsWith('/api/i18n/')),
  ).toHaveLength(0)

  await page.evaluate(() => {
    window.__mockEngineState = { ready: true, fullyReady: false, error: null }
    window.dispatchEvent(new CustomEvent('animelab:engine-ready'))
  })

  await expect(page.getByRole('heading', { name: 'Bibliothèque', exact: true })).toBeVisible()
})

test('android engine boot error displays alert and retry button inside SPA shell', async ({
  page,
}) => {
  await installation(page, { android: true, completed: true })
  await page.addInitScript(() => {
    window.__mockEngineState = { ready: false, fullyReady: false, error: null }
    window.AnimeLabAndroid = {
      getEngineState: () => JSON.stringify(window.__mockEngineState),
      getPlatformInfo: () =>
        JSON.stringify({ os: 'android', runtime: 'android', sdk: 34, edgeToEdge: true }),
      syncSystemBars: () => {},
      haptic: () => {},
      setKeepScreenOn: () => {},
    }
  })

  await page.goto('/app/library')
  await expect(page.getByText('Démarrage du moteur…', { exact: true })).toBeVisible()

  await page.evaluate(() => {
    window.__mockEngineState = { ready: false, fullyReady: false, error: 'Python init failure' }
    window.dispatchEvent(
      new CustomEvent('animelab:engine-error', { detail: 'Python init failure' }),
    )
  })

  await expect(page.getByRole('alert')).toContainText('Python init failure')
  await expect(page.getByRole('button', { name: 'Réessayer', exact: true })).toBeVisible()
})

test('android progressive shell supports full first-run onboarding once engine becomes ready', async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 850 })
  await installation(page, { android: true, completed: false })
  await page.addInitScript(() => {
    window.__mockEngineState = { ready: false, fullyReady: false, error: null }
    window.AnimeLabAndroid = {
      getEngineState: () => JSON.stringify(window.__mockEngineState),
      getPlatformInfo: () =>
        JSON.stringify({ os: 'android', runtime: 'android', sdk: 34, edgeToEdge: true }),
      syncSystemBars: () => {},
      haptic: () => {},
      setKeepScreenOn: () => {},
    }
  })

  await page.goto('/app/')
  await expect(page.getByText('Démarrage du moteur…', { exact: true })).toBeVisible()

  await page.evaluate(() => {
    window.__mockEngineState = { ready: true, fullyReady: false, error: null }
    window.dispatchEvent(new CustomEvent('animelab:engine-ready'))
  })

  await expect(page.getByRole('heading', { name: 'Bienvenue !' })).toBeVisible()
  await page.getByRole('button', { name: 'Suivant', exact: true }).click()
  await page.getByRole('button', { name: 'Utiliser Downloads/AnimeLab', exact: true }).click()
  await page.getByRole('button', { name: 'Suivant', exact: true }).click()
  await page.getByRole('button', { name: 'Commencer', exact: true }).click()
  await expect(page).toHaveURL(/\/library$/)
  await expect(page.getByRole('heading', { name: 'Bibliothèque', exact: true })).toBeVisible()
})

test('returning users land on library by default, home prefetches lazily and proxy pool is marked experimental', async ({
  page,
}) => {
  await page.setViewportSize({ width: 1280, height: 800 })
  await page.addInitScript(() => {
    localStorage.setItem('animan_lang', 'fr')
    localStorage.setItem('animan_theme', 'dark')
    localStorage.setItem('animan_onboarding_completed', '1')
  })
  let releaseFeed
  const feedPending = new Promise((resolve) => {
    releaseFeed = resolve
  })
  const calls = []
  await page.route('**/*', async (route) => {
    const path = new URL(route.request().url()).pathname
    if (!path.startsWith('/api/')) return route.continue()
    calls.push(path)
    if (path === '/api/app/startup') {
      return route.fulfill({
        json: {
          preferences: {
            onboardingCompleted: true,
            theme: 'dark',
            palette: 'teal',
            checkUpdates: false,
            updateChannel: 'beta',
          },
          currentVersion: '0.4.0',
          runtime: 'web',
          os: 'linux',
          architecture: 'x86_64',
          storageEditable: false,
          native: null,
          downloadDirectory: '/downloads/AnimeLab',
        },
      })
    }
    if (path === '/api/favorites') {
      return route.fulfill({
        json: [
          {
            id: 1,
            title: 'Frieren',
            url: 'https://voiranime.cx/anime/frieren/',
            imageUrl: '',
            source: 'voir-anime',
            autoDownload: false,
          },
        ],
      })
    }
    if (path === '/api/download/status') return route.fulfill({ json: [] })
    if (path === '/api/download/stream') {
      return route.fulfill({
        status: 200,
        contentType: 'text/event-stream',
        body: 'data: {"tasks":[]}\n\n',
      })
    }
    if (path === '/api/media/external-player/settings') {
      return route.fulfill({ json: { available: false, detected: [] } })
    }
    if (path === '/api/home/summary') {
      return route.fulfill({
        json: {
          success: true,
          favorites: [
            {
              id: 1,
              title: 'Frieren',
              url: 'https://voiranime.cx/anime/frieren/',
              imageUrl: '',
              source: 'voir-anime',
              autoDownload: false,
            },
          ],
          recentHistory: [
            {
              id: 9,
              animeName: 'Dandadan',
              animeUrl: 'https://voiranime.cx/anime/dandadan/',
              source: 'voir-anime',
              episodeNumber: 4,
              status: 'COMPLETED',
            },
          ],
          enabledNativeSources: [
            { id: 'french-manga', name: 'French-Manga', lang: 'fr', supportsLatest: true },
            { id: 'voir-anime', name: 'VoirAnime', lang: 'fr', supportsLatest: true },
          ],
          enabledExtensions: [],
          cachedReleases: {},
        },
      })
    }
    if (path === '/api/home/feed') {
      await feedPending
      return route.fulfill({
        json: {
          success: true,
          challenges: [],
          errors: [],
          latestReleases: {
            'french-manga': [
              {
                title: 'Solo Leveling',
                url: 'https://french-manga.example/solo-leveling',
                imageUrl: '',
                source: 'french-manga',
                episodeInfo: 'Épisode 12',
              },
            ],
          },
          favorites: [],
          recentHistory: [],
          enabledNativeSources: [
            { id: 'french-manga', name: 'French-Manga', lang: 'fr', supportsLatest: true },
            { id: 'voir-anime', name: 'VoirAnime', lang: 'fr', supportsLatest: true },
          ],
          enabledExtensions: [],
        },
      })
    }
    if (path === '/api/network/proxy-pool') {
      return route.fulfill({
        json: {
          automatic: false,
          refreshing: false,
          checking: false,
          lastRefresh: null,
          total: 0,
          healthy: 0,
          importedCount: 0,
          providers: [],
          entries: [],
        },
      })
    }
    return route.fulfill({ json: {} })
  })

  await page.goto('/app/')
  await expect(page).toHaveURL(/\/app\/library$/)
  await expect(page.getByRole('heading', { name: 'Bibliothèque', exact: true })).toBeVisible()
  await expect(page.getByText('Frieren')).toBeVisible()

  // Background lazy prefetch starts even while viewing Library.
  await expect.poll(() => calls.includes('/api/home/summary')).toBe(true)

  // Navigate to Home while /api/home/feed is still loading: immediate components render cleanly.
  await page.locator('.app-sidebar a[href="/app/home"]').click()
  await expect(page).toHaveURL(/\/app\/home$/)
  await expect(page.getByRole('heading', { name: 'Flux' })).toBeVisible()
  await expect(page.getByText('Dandadan')).toBeVisible()
  await expect(page.getByRole('tab', { name: 'French-Manga' })).toBeVisible()
  await expect(page.locator('.skeleton-section')).toBeVisible()

  releaseFeed()
  await expect(page.getByText('Solo Leveling')).toBeVisible()
  await expect(page.locator('.skeleton-section')).toHaveCount(0)

  // Public proxy pool settings clearly show the Experimental badge and notice.
  await page.goto('/app/settings?tab=proxy')
  await expect(page.locator('.proxy-experimental-badge')).toHaveText(/Expérimental/i)
  await expect(page.locator('.proxy-experimental-notice')).toContainText(
    'n’est plus chargée automatiquement au démarrage',
  )
})

test('android update modal pre-selects the installed flavor while keeping both APKs selectable', async ({
  page,
}) => {
  const fullUrl =
    'https://github.com/loeuf237/animelab/releases/download/v0.4.12/AnimeLab-v0.4.12-Android-arm64.apk'
  const standardUrl =
    'https://github.com/loeuf237/animelab/releases/download/v0.4.12/AnimeLab-v0.4.12-Android-standard-arm64.apk'

  for (const [flavor, expectedUrl] of [
    ['standard', standardUrl],
    ['full', fullUrl],
  ]) {
    await mockApp(page, { lang: 'en' })
    await page.route('**/api/app/startup', (route) =>
      route.fulfill({
        json: {
          preferences: {
            onboardingCompleted: false,
            theme: 'dark',
            palette: 'teal',
            checkUpdates: true,
            updateChannel: 'beta',
          },
          currentVersion: '0.4.11',
          runtime: 'android',
          androidFlavor: flavor,
          os: 'android',
          architecture: 'arm64',
          storageEditable: false,
          downloadDirectory: '/downloads/AnimeLab',
          native: {
            android: true,
            apiLevel: 29,
            mode: 'downloads',
            authorized: true,
            destination: 'Downloads/AnimeLab',
            selectionPending: false,
            storageChosen: true,
            apkInstallSupported: flavor === 'full',
            notificationsGranted: false,
            installAppsGranted: false,
            batteryUnrestricted: false,
            error: null,
          },
        },
      }),
    )
    await page.route('**/api/app/updates', (route) =>
      route.fulfill({
        json: {
          status: 'available',
          currentVersion: '0.4.11',
          channel: 'beta',
          release: {
            version: 'v0.4.12',
            notes: '- Dual Android variants',
            url: 'https://github.com/loeuf237/animelab/releases/tag/v0.4.12',
            assets: [
              {
                name: 'AnimeLab-v0.4.12-Android-arm64.apk',
                label: 'AnimeLab-v0.4.12-Android-arm64.apk',
                url: fullUrl,
                size: 58_000_000,
              },
              {
                name: 'AnimeLab-v0.4.12-Android-standard-arm64.apk',
                label: 'AnimeLab-v0.4.12-Android-standard-arm64.apk',
                url: standardUrl,
                size: 55_000_000,
              },
            ],
          },
        },
      }),
    )
    await page.goto('/app/')
    await expect(page.getByRole('heading', { name: 'New version available!' })).toBeVisible()
    const select = page.locator('.setup-field select')
    await expect(select).toHaveValue(expectedUrl)
    await expect(select.locator('option')).toHaveCount(2)
  }
})

test('android settings allow switching between standard and full editions and show recoverable APK controls', async ({
  page,
}) => {
  const requests = []
  await mockApp(page, { lang: 'fr' })
  let currentInstallStatus = {
    state: 'idle',
    version: null,
    assetName: null,
    targetFlavor: null,
    downloadedBytes: 0,
    totalBytes: 0,
    percent: 0,
    filePath: null,
    exportedPath: null,
    manualInstallRequired: false,
    installDir: null,
    executablePath: null,
    operationId: null,
    restartRequired: false,
    message: null,
    error: null,
  }
  await page.route('**/api/app/startup', (route) =>
    route.fulfill({
      json: {
        preferences: {
          onboardingCompleted: true,
          theme: 'dark',
          palette: 'teal',
          checkUpdates: false,
          updateChannel: 'beta',
        },
        currentVersion: '0.4.12',
        runtime: 'android',
        androidFlavor: 'standard',
        os: 'android',
        architecture: 'arm64',
        storageEditable: false,
        downloadDirectory: '/downloads/AnimeLab',
        native: {
          android: true,
          apiLevel: 29,
          mode: 'downloads',
          authorized: true,
          destination: 'Downloads/AnimeLab',
          selectionPending: false,
          storageChosen: true,
          apkInstallSupported: false,
          notificationsGranted: true,
          installAppsGranted: false,
          batteryUnrestricted: true,
          error: null,
        },
      },
    }),
  )
  await page.route('**/api/app/updates/install', (route) => {
    if (route.request().method() === 'POST') {
      const body = route.request().postDataJSON()
      requests.push({ path: '/api/app/updates/install', body })
      currentInstallStatus = {
        ...currentInstallStatus,
        state: 'completed',
        version: 'v0.4.12',
        assetName: 'AnimeLab-v0.4.12-Android-arm64.apk',
        targetFlavor: body.targetFlavor,
        percent: 100,
        exportedPath: 'Downloads/AnimeLab/AnimeLab-v0.4.12-Android-arm64.apk',
        manualInstallRequired: true,
        message:
          'APK vérifié enregistré dans Downloads/AnimeLab/AnimeLab-v0.4.12-Android-arm64.apk.',
      }
      return route.fulfill({ json: currentInstallStatus })
    }
    return route.fulfill({ json: currentInstallStatus })
  })
  await page.route('**/api/app/updates/cleanup', (route) => {
    requests.push({ path: '/api/app/updates/cleanup' })
    currentInstallStatus = {
      ...currentInstallStatus,
      state: 'idle',
      exportedPath: null,
      manualInstallRequired: false,
      message: null,
    }
    return route.fulfill({
      json: { ok: true, removedPrivate: 0, removedExported: 1, removedOrphans: 0 },
    })
  })
  await page.route('**/api/system/android/storage', (route) => {
    const body = route.request().method() === 'POST' ? route.request().postDataJSON() : null
    if (body?.action) requests.push({ path: '/api/system/android/storage', body })
    return route.fulfill({
      json: {
        android: true,
        apiLevel: 29,
        mode: 'downloads',
        authorized: true,
        destination: 'Downloads/AnimeLab',
        selectionPending: false,
        storageChosen: true,
        apkInstallSupported: false,
        notificationsGranted: true,
        installAppsGranted: false,
        batteryUnrestricted: true,
        error: null,
      },
    })
  })

  await page.goto('/app/settings?tab=system')
  await expect(page.getByText('Standard (sans Anikku)')).toBeVisible()
  const switchBtn = page.getByRole('button', {
    name: /Passer à l’édition complète \(Anikku\)/,
  })
  await expect(switchBtn).toBeVisible()
  await switchBtn.click()

  expect(
    requests.some((r) => r.path === '/api/app/updates/install' && r.body?.targetFlavor === 'full'),
  ).toBe(true)
  await expect(
    page.getByText(
      'APK vérifié disponible dans : Downloads/AnimeLab/AnimeLab-v0.4.12-Android-arm64.apk',
    ),
  ).toBeVisible()

  await page.locator('.exported-apk-box').getByRole('button', { name: 'Ouvrir le dossier' }).click()
  expect(
    requests.some(
      (r) => r.path === '/api/system/android/storage' && r.body?.action === 'open_downloads',
    ),
  ).toBe(true)

  await page.getByRole('button', { name: /Supprimer l’APK téléchargé/ }).click()
  expect(requests.some((r) => r.path === '/api/app/updates/cleanup')).toBe(true)
  await expect(page.locator('.exported-apk-box')).toHaveCount(0)
})
