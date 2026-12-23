export interface LanguageInfo {
  code: string
  flag: string
  label: string
}

const LANGUAGE_MAP: Record<string, { flag: string; label: string }> = {
  all: { flag: '🌐', label: 'Multiple' },
  multi: { flag: '🌐', label: 'Multiple' },
  fr: { flag: '🇫🇷', label: 'Français' },
  en: { flag: '🇺🇸', label: 'English' },
  ja: { flag: '🇯🇵', label: '日本語' },
  jp: { flag: '🇯🇵', label: '日本語' },
  es: { flag: '🇪🇸', label: 'Español' },
  'es-419': { flag: '🇲🇽', label: 'Español (LatAm)' },
  de: { flag: '🇩🇪', label: 'Deutsch' },
  it: { flag: '🇮🇹', label: 'Italiano' },
  pt: { flag: '🇵🇹', label: 'Português' },
  'pt-br': { flag: '🇧🇷', label: 'Português (BR)' },
  ru: { flag: '🇷🇺', label: 'Русский' },
  ar: { flag: '🇸🇦', label: 'العربية' },
  zh: { flag: '🇨🇳', label: '中文' },
  'zh-hans': { flag: '🇨🇳', label: '中文 (简体)' },
  'zh-hant': { flag: '🇹🇼', label: '中文 (繁體)' },
  ko: { flag: '🇰🇷', label: '한국어' },
  id: { flag: '🇮🇩', label: 'Bahasa Indonesia' },
  tr: { flag: '🇹🇷', label: 'Türkçe' },
  pl: { flag: '🇵🇱', label: 'Polski' },
  vi: { flag: '🇻🇳', label: 'Tiếng Việt' },
  th: { flag: '🇹🇭', label: 'ไทย' },
  hi: { flag: '🇮🇳', label: 'हिन्दी' },
  nl: { flag: '🇳🇱', label: 'Nederlands' },
  ro: { flag: '🇷🇴', label: 'Română' },
  uk: { flag: '🇺🇦', label: 'Українська' },
  cs: { flag: '🇨🇿', label: 'Čeština' },
  el: { flag: '🇬🇷', label: 'Ελληνικά' },
  hu: { flag: '🇭🇺', label: 'Magyar' },
  fa: { flag: '🇮🇷', label: 'فارسی' },
}

export function normalizeLangCode(code?: string | null): string {
  const clean = (code || 'all').trim().toLowerCase().replace('_', '-')
  if (!clean || clean === 'multi' || clean === 'other') return 'all'
  return clean
}

export function getLanguageInfo(code?: string | null): LanguageInfo {
  const norm = normalizeLangCode(code)
  const exact = LANGUAGE_MAP[norm]
  if (exact) return { code: norm, ...exact }
  const base = norm.split('-')[0] || norm
  const fallback = LANGUAGE_MAP[base]
  if (fallback) return { code: norm, ...fallback }
  return { code: norm, flag: '🌐', label: norm.toUpperCase() }
}
