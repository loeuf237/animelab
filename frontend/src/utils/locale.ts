import { ref } from 'vue'
import manifest from '@locales/manifest.json'
import english from '@/locales/en.json'

export interface LocaleMeta {
  code: string
  nativeName: string
  dir: 'ltr' | 'rtl'
  fallback: readonly string[]
  tier: 'official' | 'community'
  aliases: readonly string[]
  completion?: number
}

interface RawManifest {
  contributeUrl?: string
  languages?: {
    code: string
    nativeName?: string
    dir?: string
    fallback?: string[]
    tier?: string
    aliases?: string[]
  }[]
}

const rawManifest = manifest as RawManifest

export const CONTRIBUTE_TRANSLATIONS_URL: string =
  rawManifest.contributeUrl || 'https://github.com/loeuf237/animelab/blob/main/docs/TRANSLATING.md'

export const LOCALE_MANIFEST: readonly LocaleMeta[] = (rawManifest.languages || []).map(
  (entry) => ({
    code: entry.code,
    nativeName: entry.nativeName || entry.code,
    dir: entry.dir === 'rtl' ? 'rtl' : 'ltr',
    fallback: Array.isArray(entry.fallback) && entry.fallback.length ? entry.fallback : ['en'],
    tier: entry.tier === 'official' ? 'official' : 'community',
    aliases: Array.isArray(entry.aliases) ? entry.aliases : [],
  }),
)

export const SUPPORTED_LANGUAGES: readonly string[] = LOCALE_MANIFEST.map((entry) => entry.code)
export type Language = string

const META_BY_CODE = new Map<string, LocaleMeta>()
const EXACT_MATCH = new Map<string, string>()
const PRIMARY_MATCH = new Map<string, string>()

for (const meta of LOCALE_MANIFEST) {
  META_BY_CODE.set(meta.code, meta)
  const lower = meta.code.toLowerCase()
  EXACT_MATCH.set(lower, meta.code)
  const codePrimary = lower.split('-')[0] || lower
  if (!PRIMARY_MATCH.has(codePrimary)) PRIMARY_MATCH.set(codePrimary, meta.code)
  for (const alias of meta.aliases) {
    const normAlias = alias.toLowerCase().replace(/_/g, '-')
    if (!EXACT_MATCH.has(normAlias)) EXACT_MATCH.set(normAlias, meta.code)
    const aliasPrimary = normAlias.split('-')[0] || normAlias
    if (!PRIMARY_MATCH.has(aliasPrimary)) PRIMARY_MATCH.set(aliasPrimary, meta.code)
  }
}

export function getLocaleMeta(lang: string): LocaleMeta {
  const matched = matchSupportedLanguage(lang)
  if (matched) {
    const hit = META_BY_CODE.get(matched)
    if (hit) return hit
  }
  return (
    LOCALE_MANIFEST[0] || {
      code: 'fr',
      nativeName: 'Français',
      dir: 'ltr',
      fallback: ['en'],
      tier: 'official',
      aliases: [],
    }
  )
}

export function matchSupportedLanguage(value: unknown): Language | null {
  if (typeof value !== 'string') return null
  const cleaned = value.trim().split('.')[0]?.split('@')[0]?.replace(/_/g, '-').toLowerCase()
  if (!cleaned || cleaned === '*' || cleaned === 'c' || cleaned === 'posix') return null
  const exact = EXACT_MATCH.get(cleaned)
  if (exact) return exact
  const primary = cleaned.split('-')[0]
  return primary ? (PRIMARY_MATCH.get(primary) ?? null) : null
}

export function isSupportedLanguage(value: unknown): value is Language {
  return typeof value === 'string' && SUPPORTED_LANGUAGES.includes(value)
}

const LANG_PATTERN = SUPPORTED_LANGUAGES.map((code) =>
  code.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'),
).join('|')

export function readPreference(name: string): string | null {
  try {
    if (typeof localStorage === 'undefined') return null
    const current = localStorage.getItem(`animelab_${name}`)
    if (current !== null) return current
    const legacy = localStorage.getItem(`animan_${name}`)
    if (legacy !== null) {
      try {
        localStorage.setItem(`animelab_${name}`, legacy)
      } catch {
        /* A read-only profile still retains its existing preference. */
      }
    }
    return legacy
  } catch {
    return null
  }
}

export function writePreference(name: string, value: string) {
  try {
    localStorage.setItem(`animelab_${name}`, value)
  } catch {
    /* Browser preferences remain optional. */
  }
}

export function resolveClientLanguage(): Language {
  let saved: string | null = null
  try {
    const query =
      typeof location !== 'undefined' ? new URLSearchParams(location.search).get('lang') : null
    const cookie =
      typeof document !== 'undefined'
        ? document.cookie.match(
            new RegExp(`(?:^|;\\s*)animelab_lang=(${LANG_PATTERN})(?:;|$)`, 'i'),
          )?.[1] ||
          document.cookie.match(
            new RegExp(`(?:^|;\\s*)animan_lang=(${LANG_PATTERN})(?:;|$)`, 'i'),
          )?.[1]
        : null
    let local: string | null = null
    try {
      local = readPreference('lang')
    } catch {
      /* Cookies and detection still work. */
    }
    saved =
      [query, cookie, local]
        .map((candidate) => matchSupportedLanguage(candidate))
        .find((matched): matched is string => Boolean(matched)) || null
  } catch {
    /* Browser storage may be unavailable. */
  }
  if (saved) return saved
  const languages =
    typeof navigator !== 'undefined'
      ? navigator.languages?.length
        ? navigator.languages
        : navigator.language
          ? [navigator.language]
          : []
      : ['fr']
  for (const tag of languages) {
    const matched = matchSupportedLanguage(tag)
    if (matched) return matched
  }
  return 'en'
}

export const language = ref<Language>(resolveClientLanguage())

const catalog: Record<string, string> = english
const patterns = Object.entries(catalog)
  .filter(([key]) => /\{\d+\}/.test(key))
  .sort(([a], [b]) => b.replace(/\{\d+\}/g, '').length - a.replace(/\{\d+\}/g, '').length)
  .map(([key, translation]) => {
    const names: string[] = []
    const expression = key
      .split(/(\{\d+\})/)
      .map((chunk) => {
        if (/^\{\d+\}$/.test(chunk)) {
          names.push(chunk)
          return '(.*?)'
        }
        return chunk.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
      })
      .join('')
    return { expression: new RegExp('^' + expression + '$', 's'), names, translation }
  })

export function tx(value: unknown): string {
  const text = value == null ? '' : String(value)
  if (language.value === 'fr') return text
  if (catalog[text]) return catalog[text]
  for (const pattern of patterns) {
    const match = text.match(pattern.expression)
    if (match) {
      let result = pattern.translation
      pattern.names.forEach((name, index) => {
        result = result.split(name).join(tx(match[index + 1]))
      })
      return result
    }
  }
  return text
}

export interface ProblemMessageInput {
  i18nKey?: string | null
  params?: Record<string, string | number | boolean> | null
  messageKey: string
}

export type ProblemTranslator = (problem: ProblemMessageInput) => string | null
let problemTranslator: ProblemTranslator | null = null

export function registerProblemTranslator(fn: ProblemTranslator) {
  problemTranslator = fn
}

export function translateProblem(problem: ProblemMessageInput): string {
  if (problemTranslator) {
    const translated = problemTranslator(problem)
    if (translated) return translated
  }
  return tx(problem.messageKey)
}

export function applyLanguage(lang: Language, persist = false) {
  const resolved = matchSupportedLanguage(lang) || 'fr'
  language.value = resolved
  if (typeof document !== 'undefined') {
    document.documentElement.lang = resolved
    document.documentElement.dir = getLocaleMeta(resolved).dir
    if (persist) {
      document.cookie = `animan_lang=${encodeURIComponent(resolved)};path=/;max-age=31536000;SameSite=Lax`
    }
  }
  if (persist)
    try {
      writePreference('lang', resolved)
    } catch {
      /* Session preference still applies. */
    }
}
