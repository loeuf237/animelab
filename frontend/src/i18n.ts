import { watch } from 'vue'
import { createI18n } from 'vue-i18n'
import frCommon from '@locales/fr/common.json'
import enCommon from '@locales/en/common.json'
import frErrors from '@locales/fr/errors.json'
import enErrors from '@locales/en/errors.json'
import frUi from '@locales/fr/ui.json'
import enUi from '@locales/en/ui.json'
import {
  LOCALE_MANIFEST,
  language,
  matchSupportedLanguage,
  registerProblemTranslator,
  type Language,
} from '@/utils/locale'

const frMessages = {
  ...frCommon,
  errors: frErrors,
  ui: frUi,
}

const enMessages = {
  ...enCommon,
  errors: enErrors,
  ui: enUi,
}

type MessageSchema = typeof frMessages

export const bundledCatalogs: Record<Language, Record<string, string>> = {
  fr: frCommon,
  en: enCommon,
}

const localeModules = import.meta.glob<Record<string, unknown>>([
  '../../animelab/locales/*/{common,errors,ui}.json',
  '!../../animelab/locales/{fr,en}/*.json',
])

const initialMessages: Record<string, MessageSchema> = {
  fr: frMessages,
  en: enMessages,
}

const fallbackLocale: Record<string, string[]> = { default: ['en', 'fr'] }
for (const meta of LOCALE_MANIFEST) {
  const chain = [...meta.fallback, 'en', 'fr'].filter(
    (code, idx, arr) => code !== meta.code && arr.indexOf(code) === idx,
  )
  fallbackLocale[meta.code] = chain
}

function cldrPluralRule(lang: string) {
  if (typeof Intl !== 'undefined' && typeof Intl.PluralRules === 'function') {
    const order = ['zero', 'one', 'two', 'few', 'many', 'other']
    const pr = new Intl.PluralRules(lang)
    return (choice: number, choicesLength: number): number => {
      if (choice === 0) return 0
      const idx = order.indexOf(pr.select(Math.abs(choice)))
      return idx >= 0 && idx < choicesLength ? idx : choicesLength - 1
    }
  }
  return (choice: number, choicesLength: number): number =>
    Math.min(choice === 1 ? 1 : 2, choicesLength - 1)
}

const pluralRules: Record<string, (choice: number, choicesLength: number) => number> = {}
for (const meta of LOCALE_MANIFEST) {
  if (meta.code !== 'en' && meta.code !== 'fr') {
    pluralRules[meta.code] = cldrPluralRule(meta.code)
  }
}

export const i18n = createI18n({
  legacy: false,
  locale: initialMessages[language.value] ? language.value : 'en',
  fallbackLocale,
  messages: initialMessages,
  pluralRules,
})

const loadedLocales = new Set<string>(['fr', 'en'])
const pendingLoads = new Map<string, Promise<void>>()

export async function ensureLocaleLoaded(lang: Language): Promise<void> {
  const resolved = matchSupportedLanguage(lang) || 'en'
  if (loadedLocales.has(resolved)) return
  const existing = pendingLoads.get(resolved)
  if (existing) return existing

  const task = (async () => {
    const prefix = `../../animelab/locales/${resolved}/`
    const loadJson = async (ns: string): Promise<Record<string, unknown>> => {
      const loader = localeModules[`${prefix}${ns}.json`]
      if (!loader) return {}
      const mod = await loader()
      const data =
        mod && typeof mod === 'object' && 'default' in mod
          ? (mod.default as Record<string, unknown>)
          : mod
      return data && typeof data === 'object' ? data : {}
    }

    const [common, errors, ui] = await Promise.all([
      loadJson('common'),
      loadJson('errors'),
      loadJson('ui'),
    ])
    bundledCatalogs[resolved] = common as Record<string, string>
    i18n.global.setLocaleMessage(resolved, {
      ...common,
      errors,
      ui,
    } as MessageSchema)
    loadedLocales.add(resolved)
  })().finally(() => {
    pendingLoads.delete(resolved)
  })

  pendingLoads.set(resolved, task)
  return task
}

watch(language, (next) => {
  void ensureLocaleLoaded(next).then(() => {
    i18n.global.locale.value = next
  })
})

registerProblemTranslator((problem) => {
  const key = problem.i18nKey
  if (key && i18n.global.te(key)) {
    return i18n.global.t(key, problem.params ?? {})
  }
  return null
})

export function setI18nLocale(lang: Language) {
  i18n.global.locale.value = lang
}
