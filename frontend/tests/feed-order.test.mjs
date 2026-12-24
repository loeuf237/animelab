import test from 'node:test'
import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import ts from 'typescript'

async function loadTs(relPath, replacements = {}) {
  let code = await readFile(new URL(relPath, import.meta.url), 'utf8')
  for (const [from, to] of Object.entries(replacements)) {
    code = code
      .replaceAll(`'${from}'`, JSON.stringify(to))
      .replaceAll(`"${from}"`, JSON.stringify(to))
  }
  const transpiled = ts.transpileModule(code, {
    compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 },
  }).outputText
  return `data:text/javascript;base64,${Buffer.from(transpiled).toString('base64')}`
}

const languagesUrl = await loadTs('../src/utils/languages.ts')
const feedOrderUrl = await loadTs('../src/utils/feedOrder.ts', {
  '@/utils/languages': languagesUrl,
})
const { filterFeedExtensions, formatFeedSourceName, applyFeedOrder, moveFeedItem } = await import(
  feedOrderUrl
)

test('filterFeedExtensions keeps only system language and multiple variants for multilingual APKs', () => {
  const extensions = [
    {
      id: 'anipm-all',
      pkg: 'eu.kanade.tachiyomi.animeextension.all.anipm',
      name: 'AniPM',
      lang: 'all',
    },
    {
      id: 'anipm-fr',
      pkg: 'eu.kanade.tachiyomi.animeextension.all.anipm',
      name: 'AniPM',
      lang: 'fr',
    },
    {
      id: 'anipm-en',
      pkg: 'eu.kanade.tachiyomi.animeextension.all.anipm',
      name: 'AniPM',
      lang: 'en',
    },
    {
      id: 'anipm-es',
      pkg: 'eu.kanade.tachiyomi.animeextension.all.anipm',
      name: 'AniPM',
      lang: 'es',
    },
    {
      id: 'anipm-de',
      pkg: 'eu.kanade.tachiyomi.animeextension.all.anipm',
      name: 'AniPM',
      lang: 'de',
    },
    {
      id: 'mrm-all',
      pkg: 'eu.kanade.tachiyomi.animeextension.all.myreadingmanga',
      name: 'MyReadingManga',
      lang: 'multi',
    },
    {
      id: 'mrm-en',
      pkg: 'eu.kanade.tachiyomi.animeextension.all.myreadingmanga',
      name: 'MyReadingManga',
      lang: 'en',
    },
    {
      id: 'mrm-ja',
      pkg: 'eu.kanade.tachiyomi.animeextension.all.myreadingmanga',
      name: 'MyReadingManga',
      lang: 'ja',
    },
    // Single-language extension stays visible even if it does not match system language
    {
      id: 'xanime-en',
      pkg: 'eu.kanade.tachiyomi.animeextension.en.xanime',
      name: 'XAnime',
      lang: 'en',
    },
  ]

  const kept = filterFeedExtensions(extensions, 'fr-FR')
  assert.deepEqual(
    kept.map((e) => e.id),
    ['anipm-all', 'anipm-fr', 'mrm-all', 'xanime-en'],
  )
})

test('formatFeedSourceName disambiguates duplicate names by language tag', () => {
  assert.equal(formatFeedSourceName('Aniyomi: AniPM', 'all', 2), 'AniPM (Multi)')
  assert.equal(formatFeedSourceName('Aniyomi: AniPM', 'fr', 2), 'AniPM (FR)')
  assert.equal(formatFeedSourceName('Aniyomi: XAnime', 'en', 1), 'XAnime')
})

test('applyFeedOrder and moveFeedItem reorder sources cleanly and preserve new additions', () => {
  const items = [
    { id: 'french-manga', name: 'French-Manga' },
    { id: 'voir-anime', name: 'VoirAnime' },
    { id: 'xanime', name: 'XAnime' },
    { id: 'anipm-fr', name: 'AniPM' },
  ]
  const ordered = applyFeedOrder(items, ['xanime', 'removed-ext', 'french-manga'])
  assert.deepEqual(
    ordered.map((x) => x.id),
    ['xanime', 'french-manga', 'voir-anime', 'anipm-fr'],
  )

  const ids = ordered.map((x) => x.id)
  assert.deepEqual(moveFeedItem(ids, 'anipm-fr', 'top'), [
    'anipm-fr',
    'xanime',
    'french-manga',
    'voir-anime',
  ])
  assert.deepEqual(moveFeedItem(ids, 'french-manga', 'up'), [
    'french-manga',
    'xanime',
    'voir-anime',
    'anipm-fr',
  ])
  assert.deepEqual(moveFeedItem(ids, 'xanime', 'down'), [
    'french-manga',
    'xanime',
    'voir-anime',
    'anipm-fr',
  ])
})
