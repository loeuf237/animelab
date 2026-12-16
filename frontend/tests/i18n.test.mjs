import assert from 'node:assert/strict'
import { readdir, readFile } from 'node:fs/promises'
import { test } from 'node:test'
import ts from 'typescript'
import { createPinia, setActivePinia } from 'pinia'
const inline = (value) => `data:text/javascript;base64,${Buffer.from(value).toString('base64')}`
const english = JSON.parse(await readFile(new URL('../src/locales/en.json', import.meta.url)))
const manifest = JSON.parse(
  await readFile(new URL('../../animelab/locales/manifest.json', import.meta.url), 'utf8'),
)
async function load(path, replacements = {}) {
  let code = ts.transpileModule(await readFile(new URL(path, import.meta.url), 'utf8'), {
    compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 },
  }).outputText
  for (const [name, value] of Object.entries(replacements))
    code = code.replaceAll(`'${name}'`, JSON.stringify(value))
  return inline(code)
}
const jsonUrl = inline(`export default ${JSON.stringify(english)};`)
const manifestUrl = inline(`export default ${JSON.stringify(manifest)};`)
const localeUrl = await load('../src/utils/locale.ts', {
  vue: import.meta.resolve('vue'),
  '@/locales/en.json': jsonUrl,
  '@locales/manifest.json': manifestUrl,
})
const locale = await import(localeUrl)
const preferencesUrl = await load('../src/stores/sourcePreferences.ts', {
  vue: import.meta.resolve('vue'),
  pinia: import.meta.resolve('pinia'),
  '@/utils/locale': localeUrl,
})
const { useSourcePreferences } = await import(preferencesUrl)

test('browser language detection respects explicit preferences and restricted storage', (t) => {
  const originals = Object.fromEntries(
    ['document', 'location', 'navigator', 'localStorage'].map((key) => [
      key,
      Object.getOwnPropertyDescriptor(globalThis, key),
    ]),
  )
  t.after(() => {
    for (const [key, value] of Object.entries(originals))
      if (value) Object.defineProperty(globalThis, key, value)
      else delete globalThis[key]
  })
  const values = new Map()
  for (const [key, value] of Object.entries({
    document: { cookie: '' },
    location: { search: '' },
    navigator: { languages: ['en-GB', 'fr'], language: 'en-GB' },
    localStorage: { getItem: (key) => values.get(key) || null },
  }))
    Object.defineProperty(globalThis, key, { configurable: true, value })
  assert.equal(locale.resolveClientLanguage(), 'en')
  globalThis.navigator.languages = ['fr-CA', 'en']
  assert.equal(locale.resolveClientLanguage(), 'fr')
  values.set('animan_lang', 'en')
  assert.equal(locale.resolveClientLanguage(), 'en')
  globalThis.document.cookie = 'animan_lang=fr'
  assert.equal(locale.resolveClientLanguage(), 'fr')
  globalThis.location.search = '?lang=en'
  assert.equal(locale.resolveClientLanguage(), 'en')
  globalThis.location.search = '?lang=invalid'
  globalThis.localStorage.getItem = () => {
    throw new Error('blocked')
  }
  assert.equal(locale.resolveClientLanguage(), 'fr')
})

test('default source follows language until an explicit choice is saved', (t) => {
  const original = Object.getOwnPropertyDescriptor(globalThis, 'localStorage')
  const values = new Map()
  Object.defineProperty(globalThis, 'localStorage', {
    configurable: true,
    value: {
      getItem: (key) => values.get(key) || null,
      setItem: (key, value) => values.set(key, value),
    },
  })
  t.after(() => {
    if (original) Object.defineProperty(globalThis, 'localStorage', original)
    else delete globalThis.localStorage
    locale.language.value = 'fr'
  })
  locale.language.value = 'en'
  setActivePinia(createPinia())
  const prefs = useSourcePreferences()
  assert.equal(prefs.defaultSource, 'animepahe')
  locale.language.value = 'fr'
  assert.equal(prefs.defaultSource, 'french-manga')
  prefs.setDefault('voir-anime')
  locale.language.value = 'en'
  assert.equal(prefs.defaultSource, 'voir-anime')
  setActivePinia(createPinia())
  assert.equal(useSourcePreferences().defaultSource, 'voir-anime')
})

test('English covers labels, parameterized notifications and genuine decoder failures', () => {
  locale.language.value = 'en'
  assert.equal(locale.tx('Ouvrir la recherche'), 'Open search')
  assert.equal(locale.tx('Épisode 9 VF ajouté à la file.'), 'Episode 9 VF added to queue.')
  assert.equal(locale.tx('Bibliothèque vidée.'), 'Library cleared.')
  assert.equal(
    locale.tx(
      'Échec du téléchargement des sous-titres : Sous-titres 1: Délai réseau dépassé après 3 tentatives',
    ),
    'Subtitle download failed: Subtitles 1: Network timeout after 3 attempts',
  )
  assert.equal(locale.tx('One Piece - Saison 23'), 'One Piece - Saison 23')
  locale.language.value = 'fr'
  assert.equal(locale.tx('Ouvrir la recherche'), 'Ouvrir la recherche')
})

test('legacy browser preferences migrate once without replacing modern choices', (t) => {
  const original = Object.getOwnPropertyDescriptor(globalThis, 'localStorage')
  const values = new Map([
    ['animan_theme', 'dark'],
    ['animan_pinned_sources', '["voir-anime"]'],
    ['animan_default_source', 'voir-anime'],
  ])
  Object.defineProperty(globalThis, 'localStorage', {
    configurable: true,
    value: {
      getItem: (key) => values.get(key) ?? null,
      setItem: (key, value) => values.set(key, value),
    },
  })
  t.after(() => {
    if (original) Object.defineProperty(globalThis, 'localStorage', original)
    else delete globalThis.localStorage
  })
  assert.equal(locale.readPreference('theme'), 'dark')
  assert.equal(values.get('animelab_theme'), 'dark')
  values.set('animelab_theme', 'light')
  assert.equal(locale.readPreference('theme'), 'light')
  setActivePinia(createPinia())
  const prefs = useSourcePreferences()
  assert.deepEqual(prefs.pinned, ['voir-anime'])
  assert.equal(prefs.defaultSource, 'voir-anime')
  prefs.setDefault('animepahe')
  assert.equal(values.get('animelab_default_source'), 'animepahe')
  assert.equal(values.get('animan_default_source'), 'voir-anime')
  Object.defineProperty(globalThis, 'localStorage', {
    configurable: true,
    value: {
      getItem: (key) => (key === 'animan_theme' ? 'dark' : null),
      setItem: () => {
        throw new Error('Read only')
      },
    },
  })
  assert.equal(locale.readPreference('theme'), 'dark')
})

test('SUPPORTED_LANGUAGES, matchSupportedLanguage, RTL dir, and isSupportedLanguage work across 10 locales', (t) => {
  assert.deepEqual(
    [...locale.SUPPORTED_LANGUAGES],
    ['fr', 'en', 'es', 'pt-BR', 'ar', 'de', 'it', 'ru', 'ja', 'zh-Hans'],
  )
  assert.equal(locale.isSupportedLanguage('fr'), true)
  assert.equal(locale.isSupportedLanguage('pt-BR'), true)
  assert.equal(locale.isSupportedLanguage('zh-Hans'), true)
  assert.equal(locale.isSupportedLanguage('es'), true)
  assert.equal(locale.isSupportedLanguage('sv'), false)
  assert.equal(locale.isSupportedLanguage(''), false)
  assert.equal(locale.isSupportedLanguage(null), false)

  assert.equal(locale.matchSupportedLanguage('pt-br'), 'pt-BR')
  assert.equal(locale.matchSupportedLanguage('zh-CN'), 'zh-Hans')
  assert.equal(locale.matchSupportedLanguage('es-MX'), 'es')
  assert.equal(locale.matchSupportedLanguage('ar-SA'), 'ar')
  assert.equal(locale.matchSupportedLanguage('sv-SE'), null)

  const originalDoc = Object.getOwnPropertyDescriptor(globalThis, 'document')
  const docElement = { lang: 'fr', dir: 'ltr' }
  Object.defineProperty(globalThis, 'document', {
    configurable: true,
    value: { documentElement: docElement, cookie: '' },
  })
  t.after(() => {
    locale.applyLanguage('fr')
    if (originalDoc) Object.defineProperty(globalThis, 'document', originalDoc)
    else delete globalThis.document
  })
  locale.applyLanguage('ar')
  assert.equal(docElement.lang, 'ar')
  assert.equal(docElement.dir, 'rtl')
  locale.applyLanguage('fr')
  assert.equal(docElement.lang, 'fr')
  assert.equal(docElement.dir, 'ltr')
})

test('ui.json locales maintain identical keys and interpolation placeholders across all 10 languages', async () => {
  const enUi = JSON.parse(
    await readFile(new URL('../../animelab/locales/en/ui.json', import.meta.url), 'utf8'),
  )
  const enKeys = Object.keys(enUi).sort()
  assert.ok(enKeys.length > 800, 'expected shared ui.json catalog entries')
  const placeholderNames = (msg) =>
    [...msg.matchAll(/\{([a-zA-Z0-9_]+)\}/g)].map((m) => m[1]).sort()

  for (const lang of locale.SUPPORTED_LANGUAGES) {
    const langUi = JSON.parse(
      await readFile(new URL(`../../animelab/locales/${lang}/ui.json`, import.meta.url), 'utf8'),
    )
    assert.deepEqual(Object.keys(langUi).sort(), enKeys, `key mismatch in ${lang}/ui.json`)
    for (const key of enKeys) {
      assert.deepEqual(
        placeholderNames(langUi[key]),
        placeholderNames(enUi[key]),
        `placeholder mismatch on ${lang} ui.${key}`,
      )
    }
  }
})

test('Vue views and TS modules retain zero static literal or template tx() calls', async () => {
  const srcRoot = new URL('../src/', import.meta.url)
  async function walk(dirUrl) {
    const out = []
    for (const entry of await readdir(dirUrl, { withFileTypes: true })) {
      const child = new URL(entry.name + (entry.isDirectory() ? '/' : ''), dirUrl)
      if (entry.isDirectory()) out.push(...(await walk(child)))
      else if (entry.name.endsWith('.vue') || entry.name.endsWith('.ts')) out.push(child)
    }
    return out
  }
  const violations = []
  for (const fileUrl of await walk(srcRoot)) {
    if (fileUrl.pathname.endsWith('/utils/locale.ts')) continue
    const text = await readFile(fileUrl, 'utf8')
    let idx = 0
    while (true) {
      const pos = text.indexOf('tx(', idx)
      if (pos === -1) break
      if (pos > 0 && /[a-zA-Z0-9_]/.test(text[pos - 1])) {
        idx = pos + 3
        continue
      }
      let depth = 0,
        i = pos + 2,
        inStr = null,
        hasStr = false,
        esc = false
      for (; i < text.length; i++) {
        const ch = text[i]
        if (inStr) {
          if (esc) esc = false
          else if (ch === '\\') esc = true
          else if (ch === inStr) inStr = null
        } else if (ch === "'" || ch === '"' || ch === '`') {
          inStr = ch
          hasStr = true
        } else if (ch === '(') depth++
        else if (ch === ')') {
          depth--
          if (depth === 0) break
        }
      }
      if (hasStr) violations.push(`${fileUrl.pathname}: ${text.slice(pos, i + 1)}`)
      idx = pos + 3
    }
  }
  assert.deepEqual(violations, [])
})
