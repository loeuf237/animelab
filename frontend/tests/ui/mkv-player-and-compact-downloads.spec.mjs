import { test, expect } from '@playwright/test'
import { mockApp } from './fixtures.mjs'

async function noOverflow(page) {
  const width = page.viewportSize().width
  await expect
    .poll(async () => {
      const size = await page.evaluate(() => ({
        viewport: innerWidth,
        document: document.documentElement.scrollWidth,
        body: document.body.scrollWidth,
      }))
      return size.viewport === width && size.document <= width + 1 && size.body <= width + 1
        ? null
        : size
    })
    .toBeNull()
}

for (const width of [390, 1280]) {
  test(`integrated player handles local MKV multi-audio, embedded subtitles, and system player button at ${width}px`, async ({
    page,
  }) => {
    await page.setViewportSize({ width, height: 820 })
    await mockApp(page, {
      taskList: [],
      externalPlayerSettings: {
        available: true,
        platform: width > 768 ? 'desktop' : 'android',
        clientLocal: true,
        preset: 'none',
        customPath: '',
        preferExternal: false,
        configured: true,
        resolvedPath: width > 768 ? '/usr/bin/xdg-open' : 'android-intent',
        detected: [
          { id: 'system', label: 'Lecteur par défaut du système', path: '/usr/bin/xdg-open' },
        ],
      },
    })

    await page.route('**/api/anime/detail*', (route) =>
      route.fulfill({
        json: {
          success: true,
          source: 'voir-anime',
          sourceName: 'VoirAnime',
          isFavorite: false,
          autoDownload: false,
          downloadedEpisodes: [1],
          watchedEpisodes: [],
          totalEpisodes: 1,
          downloadedCount: 1,
          watchedCount: 0,
          anime: {
            title: 'Frieren Dual Audio',
            url: 'https://voiranime.example/anime/frieren/',
            imageUrl: '',
            source: 'voir-anime',
            version: 'MULTI',
            genres: ['Fantasy'],
            episodes: [
              {
                number: 1,
                title: 'La fin du voyage',
                version: 'MULTI',
                playerUrl: 'https://voiranime.example/anime/frieren/ep-1/',
                downloadPageUrl: 'https://voiranime.example/anime/frieren/ep-1/',
                isDownloaded: true,
                isWatched: false,
                downloadTaskId: 'mkv-42',
              },
            ],
          },
        },
      }),
    )

    await page.route('**/api/playback/session', (route) =>
      route.fulfill({
        json: {
          sessionId: 'f'.repeat(32),
          source: 'voir-anime',
          animeUrl: 'https://voiranime.example/anime/frieren/',
          episodeNumber: 1,
          version: 'MULTI',
          positionSeconds: 0,
          durationSeconds: 0,
          selection: { quality: 'HD', server: 'auto', subtitle: null, audio: null },
        },
      }),
    )

    await page.route('**/api/media/stream/resolve*', (route) =>
      route.fulfill({
        json: {
          success: true,
          isDownloaded: true,
          isHls: false,
          sourceType: 'local',
          taskId: 'mkv-42',
          container: 'mkv',
          streamUrl: '/api/media/stream/mkv-42',
          title: 'Frieren Dual Audio - Épisode 1',
          serverType: 'Disque dur (Local)',
          selectedQuality: 'Original (Local)',
          qualities: {},
          audioTracks: [
            {
              index: 0,
              streamIndex: 1,
              srclang: 'ja',
              label: 'Japonais (VO)',
              codec: 'aac',
              channels: 2,
              default: true,
              src: '/api/media/stream/mkv-42?audioTrack=0',
            },
            {
              index: 1,
              streamIndex: 2,
              srclang: 'fr',
              label: 'Français (VF)',
              codec: 'aac',
              channels: 2,
              default: false,
              src: '/api/media/stream/mkv-42?audioTrack=1',
            },
          ],
          subtitles: [
            {
              kind: 'subtitles',
              label: 'Français (Complet)',
              srclang: 'fr',
              src: '/api/media/stream/mkv-42/embedded-subtitle/3',
              default: true,
              embedded: true,
              codec: 'ass',
            },
            {
              kind: 'subtitles',
              label: 'English',
              srclang: 'en',
              src: '/api/media/stream/mkv-42/embedded-subtitle/4',
              default: false,
              embedded: true,
              codec: 'srt',
            },
          ],
        },
      }),
    )

    await page.route('**/api/media/stream/mkv-42*', (route) => {
      if (route.request().url().includes('/embedded-subtitle/')) {
        return route.fulfill({
          status: 200,
          contentType: 'text/vtt',
          body: 'WEBVTT\n\n00:00:00.000 --> 00:00:05.000\nSous-titre MKV natif\n',
        })
      }
      return route.fulfill({ status: 200, contentType: 'video/mp4', body: '' })
    })

    await page.goto(
      '/app/anime?url=' +
        encodeURIComponent('https://voiranime.example/anime/frieren/') +
        '&source=voir-anime',
    )

    await page.locator('.anikku-ep-item').first().click()
    const modal = page.locator('.player-modal')
    await expect(modal).toBeVisible()
    await expect(modal.locator('.local-badge')).toBeVisible()
    await expect(modal.getByTestId('player-media-pill')).toContainText('MKV')
    await expect(modal.getByTestId('player-media-pill')).toContainText('2 audio')
    await expect(modal.getByTestId('player-media-pill')).toContainText('2 CC')

    if (width > 768) {
      await expect(modal.locator('.player-external-btn')).toContainText('Lecteur système')
    }

    await modal.getByTestId('player-tracks-btn').click()
    const sheet = modal.getByTestId('player-tracks-sheet')
    await expect(sheet).toBeVisible()
    await expect(sheet.getByTestId('audio-track-option-0')).toContainText('Japonais (VO)')
    await expect(sheet.getByTestId('audio-track-option-1')).toContainText('Français (VF)')
    await expect(sheet.getByTestId('subtitle-track-option-0')).toContainText('MKV • ASS')

    // Switch audio track to VF -> video src reloads with ?audioTrack=1
    await sheet.getByTestId('audio-track-option-1').click()
    await expect(modal.locator('video.video-element')).toHaveAttribute(
      'src',
      '/api/media/stream/mkv-42?audioTrack=1',
    )

    // Switch embedded subtitle to English
    await sheet.getByTestId('subtitle-track-option-1').click()
    await expect(sheet.getByTestId('subtitle-track-option-1')).toHaveClass(/active/)

    await noOverflow(page)
  })
}

test('mobile completed download card is compact and moves secondary actions to overflow sheet', async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 820 })
  await mockApp(page, {
    taskList: [
      {
        id: 501,
        animeName: 'Sousou no Frieren Saison 2',
        animeUrl: 'https://voiranime.example/anime/frieren-s2/',
        episodeNumber: 7,
        fileName: 'Sousou no Frieren Saison 2 - Episode 7 [VOSTFR].mkv',
        savePath: '/storage/emulated/0/Download/AnimeLab/Frieren/ep7.mkv',
        source: 'voir-anime',
        version: 'VOSTFR',
        selectedQuality: '1080p',
        status: 'COMPLETED',
        totalBytes: 368 * 1024 * 1024,
        downloadedBytes: 368 * 1024 * 1024,
        speedBytes: 0,
        progress: 100,
        verificationStatus: 'VALID',
        formattedDuration: '24m 10s',
        exportStatus: 'EXPORTED',
      },
    ],
  })

  await page.goto('/app/downloads')
  await page.locator('.download-tabs > button').nth(1).click()
  const card = page.locator('.task-row-card.status-completed').first()
  await expect(card).toBeVisible()
  await expect(card.getByTestId('task-compact-meta')).toContainText('Ép. 7')
  await expect(card.getByTestId('task-compact-meta')).toContainText('VOSTFR')
  await expect(card.getByTestId('task-compact-meta')).toContainText('MKV · 1080p')
  await expect(card.locator('.progress-bar-container')).toBeHidden()

  const box = await card.boundingBox()
  expect(box).not.toBeNull()
  expect(box.height).toBeLessThanOrEqual(98)

  await card.getByTestId('task-overflow-501').click()
  const menu = page.getByTestId('task-overflow-menu-501')
  await expect(menu).toBeVisible()
  await expect(menu.getByRole('menuitem', { name: 'Pistes et format' })).toBeVisible()
  await expect(menu.getByRole('menuitem', { name: 'Supprimer de la liste' })).toBeVisible()
  await noOverflow(page)
})
