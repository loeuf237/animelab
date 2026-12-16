import { watch } from 'vue'
import { createI18n } from 'vue-i18n'
import frCommon from '@locales/fr/common.json'
import enCommon from '@locales/en/common.json'
import frErrors from '@locales/fr/errors.json'
import enErrors from '@locales/en/errors.json'
import { language, registerProblemTranslator, type Language } from '@/utils/locale'

export const bundledCatalogs: Record<Language, Record<string, string>> = {
  fr: frCommon,
  en: enCommon,
}

const messages = {
  fr: {
    ...frCommon,
    errors: frErrors,
  },
  en: {
    ...enCommon,
    errors: enErrors,
  },
}

export const i18n = createI18n({
  legacy: false,
  locale: language.value,
  fallbackLocale: 'fr',
  messages,
})

watch(language, (next) => {
  i18n.global.locale.value = next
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
