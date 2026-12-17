import { test, expect } from '@playwright/test'
import { mockApp } from './fixtures.mjs'

async function setupVerificationScenario(
  page,
  {
    platform = 'android',
    webviewAvailable = true,
    browsers = [],
    clientLocal = true,
    challengeActive = true,
    homeSummary = null,
    homeFeedDelayMs = 0,
  } = {},
) {
  const calls = []
  let challengeStillActive = challengeActive
  let activeJob = null

  await mockApp(page)
  await page.route('**/*', async (route) => {
    const req = route.request()
    const url = new URL(req.url())
    if (!url.pathname.startsWith('/api/')) return route.continue()

    if (url.pathname === '/api/app/startup') {
      return route.fulfill({
        json: {
          preferences: {
            onboardingCompleted: true,
            theme: 'dark',
            palette: 'teal',
          },
          currentVersion: '0.4.0',
          runtime: platform === 'android' ? 'android' : 'desktop',
          os: platform === 'android' ? 'android' : 'linux',
          architecture: 'arm64',
        },
      })
    }

    if (url.pathname === '/api/network/sessions') {
      calls.push(url.pathname)
      return route.fulfill({
        json: {
          browsers,
          webviewAvailable,
          platform,
          clientLocal,
          preferredMode: webviewAvailable ? 'webview' : browsers.length ? 'browser' : null,
          modes: [
            { id: 'manual', available: true, capturesCookies: false, reason: null },
            {
              id: 'browser',
              available: clientLocal && browsers.length > 0 && platform !== 'android',
              capturesCookies: true,
              reason: platform === 'android' ? 'android_no_desktop_browser' : null,
            },
            {
              id: 'webview',
              available: clientLocal && webviewAvailable,
              capturesCookies: true,
              reason: clientLocal ? null : 'remote_client',
            },
          ],
          sessions: challengeStillActive
            ? [
                {
                  domain: 'w16.french-manga.net',
                  verificationRequired: true,
                  usesProxy: false,
                  preferredMode: webviewAvailable ? 'webview' : browsers.length ? 'browser' : null,
                  modes: [
                    {
                      id: 'webview',
                      available: clientLocal && webviewAvailable,
                      capturesCookies: true,
                      reason: null,
                    },
                    {
                      id: 'browser',
                      available: clientLocal && browsers.length > 0 && platform !== 'android',
                      capturesCookies: true,
                      reason: null,
                    },
                  ],
                },
              ]
            : [],
        },
      })
    }

    if (url.pathname === '/api/network/verification' && req.method() === 'POST') {
      const body = req.postDataJSON() || {}
      calls.push(`${url.pathname}:${body.mode}`)
      activeJob = {
        id: 'job-42',
        domain: body.domain || 'w16.french-manga.net',
        status: 'pending',
        mode: body.mode || 'webview',
        url: 'https://w16.french-manga.net/',
      }
      return route.fulfill({ json: activeJob })
    }

    if (url.pathname === '/api/network/verification/job-42' && req.method() === 'GET') {
      return route.fulfill({ json: activeJob })
    }

    if (url.pathname === '/api/network/verification/job-42/complete' && req.method() === 'POST') {
      calls.push('/api/network/verification/complete')
      challengeStillActive = false
      if (activeJob) activeJob = { ...activeJob, status: 'completed' }
      return route.fulfill({
        json: {
          success: true,
          domain: 'w16.french-manga.net',
          sessionImported: true,
          accessVerified: true,
          resumed: 1,
        },
      })
    }

    if (url.pathname === '/api/home/summary') {
      return route.fulfill({
        json: homeSummary || {
          success: true,
          favorites: [],
          recentHistory: [],
          enabledNativeSources: [
            { id: 'french-manga', name: 'French-Manga', lang: 'fr', supportsLatest: true },
          ],
          enabledExtensions: [],
          cachedReleases: {},
        },
      })
    }

    if (url.pathname === '/api/home/feed') {
      if (homeFeedDelayMs > 0) {
        await new Promise((r) => setTimeout(r, homeFeedDelayMs))
      }
      return route.fulfill({
        json: {
          success: true,
          challenges: challengeStillActive
            ? [
                {
                  source: 'french-manga',
                  domain: 'w16.french-manga.net',
                  url: 'https://w16.french-manga.net/',
                  code: 'verification_required',
                },
              ]
            : [],
          errors: [],
          latestReleases: {
            'french-manga': challengeStillActive
              ? []
              : [
                  {
                    id: '1',
                    title: 'Frieren Verified',
                    imageUrl:
                      '/api/media/image-proxy?url=https%3A%2F%2Fw16.french-manga.net%2F1.jpg',
                    url: 'https://w16.french-manga.net/anime/1',
                    source: 'french-manga',
                  },
                ],
          },
          enabledNativeSources: [
            { id: 'french-manga', name: 'French-Manga', lang: 'fr', supportsLatest: true },
          ],
          enabledExtensions: [],
        },
      })
    }

    if (url.pathname === '/api/anime/detail' || url.pathname === '/api/anime') {
      if (challengeStillActive) {
        return route.fulfill({
          status: 409,
          json: {
            code: 'verification_required',
            domain: 'w16.french-manga.net',
            url: 'https://w16.french-manga.net/anime/1',
            error: 'Verification needed',
          },
        })
      }
      return route.fulfill({
        json: {
          success: true,
          source: 'french-manga',
          downloadedEpisodes: [],
          watchedEpisodes: [],
          anime: {
            id: '1',
            title: 'Frieren',
            imageUrl: '',
            url: 'https://w16.french-manga.net/anime/1',
            source: 'french-manga',
            episodes: [
              { number: 1, title: 'Episode 1', playerUrl: 'https://w16.french-manga.net/ep1' },
            ],
          },
        },
      })
    }

    return route.fallback()
  })

  return { calls }
}

test('Android home & detail verification stay inside in-app WebView with zero external browser links', async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 })
  const { calls } = await setupVerificationScenario(page, {
    platform: 'android',
    webviewAvailable: true,
  })

  await page.goto('/app/home')
  const verifyBtn = page.locator('.source-feed-verify-actions button').first()
  await expect(verifyBtn).toBeVisible()
  // Never expose a top-level external <a target="_blank"> on Home when WebView is available.
  await expect(page.locator('.source-feed-verify a[target="_blank"]')).toHaveCount(0)

  await verifyBtn.click()
  await expect.poll(() => calls.some((c) => c === '/api/network/verification:webview')).toBe(true)

  const doneBtn = page.locator('.source-feed-verify-actions button.btn-primary')
  await expect(doneBtn).toBeVisible()
  await doneBtn.click()
  await expect.poll(() => calls.includes('/api/network/verification/complete')).toBe(true)
})

test('VerificationPrompt on Android hides top-level target=_blank outside details and completes flow', async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 })
  const { calls } = await setupVerificationScenario(page, {
    platform: 'android',
    webviewAvailable: true,
  })

  await page.goto(
    '/app/anime?url=https%3A%2F%2Fw16.french-manga.net%2Fanime%2F1&source=french-manga',
  )
  const region = page.getByRole('region', { name: 'Accès au site bloqué' })
  await expect(region).toBeVisible()
  await expect(region.locator('> .verification-actions > a.verification-site-link')).toHaveCount(0)

  await region.locator('button.btn-primary').first().click()
  await expect.poll(() => calls.some((c) => c === '/api/network/verification:webview')).toBe(true)
  await region.getByRole('button', { name: 'J’ai terminé la vérification' }).click()
  await expect(page.locator('.tachiyomi-main-title')).toHaveText('Frieren')
})

test('Remote client without WebView or local browser keeps manual external fallback link', async ({
  page,
}) => {
  await page.setViewportSize({ width: 1280, height: 800 })
  await setupVerificationScenario(page, {
    platform: 'desktop',
    webviewAvailable: false,
    browsers: [],
    clientLocal: false,
  })

  await page.goto('/app/home')
  await expect(page.locator('.source-feed-verify a[target="_blank"]')).toHaveCount(1)
})

test('HomeView renders 12 cached cards immediately on slow network and expands via Afficher plus', async ({
  page,
}) => {
  await page.setViewportSize({ width: 1280, height: 800 })
  const cachedItems = Array.from({ length: 18 }, (_, i) => ({
    id: `cached-${i + 1}`,
    title: `Cached Anime ${i + 1}`,
    imageUrl: '',
    url: `https://w16.french-manga.net/anime/${i + 1}`,
    source: 'french-manga',
    type: 'Anime',
    episodeInfo: `Ep ${i + 1}`,
  }))

  await setupVerificationScenario(page, {
    platform: 'desktop',
    challengeActive: false,
    homeFeedDelayMs: 600,
    homeSummary: {
      success: true,
      favorites: [],
      recentHistory: [],
      enabledNativeSources: [
        { id: 'french-manga', name: 'French-Manga', lang: 'fr', supportsLatest: true },
      ],
      enabledExtensions: [],
      cachedReleases: { 'french-manga': cachedItems },
    },
  })

  await page.goto('/app/home')
  await expect(page.locator('.results-grid .poster-card')).toHaveCount(12)
  await expect(page.locator('.home-refresh-hint')).toBeVisible()
  const showMoreBtn = page.locator('.home-show-more-btn')
  await expect(showMoreBtn).toBeVisible()
  await showMoreBtn.click()
  await expect(page.locator('.results-grid .poster-card')).toHaveCount(18)
})
