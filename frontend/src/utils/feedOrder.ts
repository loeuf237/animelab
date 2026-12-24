import { normalizeLangCode } from '@/utils/languages'

export interface FeedExtensionLike {
  id?: string | number
  pkg?: string
  name: string
  lang?: string
  supportsLatest?: boolean
}

export function getUserSystemLanguage(fallback = 'fr'): string {
  const nav =
    typeof navigator !== 'undefined' && typeof navigator.language === 'string'
      ? navigator.language
      : ''
  return normalizeLangCode(nav || fallback || 'fr')
}

export function cleanExtensionDisplayName(name: string): string {
  return (name || '').replace(/^Aniyomi:\s*/i, '').trim()
}

function extensionGroupKey(ext: FeedExtensionLike): string {
  const pkg = (ext.pkg || '').trim().toLowerCase()
  if (pkg) return `pkg:${pkg}`
  return `name:${cleanExtensionDisplayName(ext.name).toLowerCase()}`
}

/**
 * Keep all single-language extensions intact, and for multi-language extensions
 * (e.g. AniPM, MyReadingManga), keep only variants matching the user's system
 * language and the "all" / "multi" variant.
 */
export function filterFeedExtensions<T extends FeedExtensionLike>(
  extensions: T[],
  systemLang?: string,
): T[] {
  if (!extensions.length) return []
  const sysFull = normalizeLangCode(systemLang || getUserSystemLanguage())
  const sysBase = sysFull.split('-')[0] || sysFull

  const langsByGroup = new Map<string, Set<string>>()
  for (const ext of extensions) {
    const key = extensionGroupKey(ext)
    let set = langsByGroup.get(key)
    if (!set) {
      set = new Set<string>()
      langsByGroup.set(key, set)
    }
    set.add(normalizeLangCode(ext.lang))
  }

  return extensions.filter((ext) => {
    const key = extensionGroupKey(ext)
    const distinctLangs = langsByGroup.get(key)
    if (!distinctLangs || distinctLangs.size <= 1) {
      return true
    }
    const lang = normalizeLangCode(ext.lang)
    if (lang === 'all') return true
    const base = lang.split('-')[0] || lang
    return lang === sysFull || base === sysBase
  })
}

export function formatFeedSourceName(
  name: string,
  lang: string | undefined,
  sameNameCount: number,
): string {
  const clean = cleanExtensionDisplayName(name)
  if (sameNameCount <= 1) return clean
  const norm = normalizeLangCode(lang)
  const tag = norm === 'all' ? 'Multi' : norm.toUpperCase()
  return `${clean} (${tag})`
}

export function applyFeedOrder<T extends { id: string }>(items: T[], customOrder: string[]): T[] {
  if (!customOrder.length || items.length <= 1) return [...items]
  const rank = new Map<string, number>()
  customOrder.forEach((id, index) => {
    if (!rank.has(id)) rank.set(id, index)
  })
  return items
    .map((item, originalIndex) => ({
      item,
      originalIndex,
      order: rank.has(item.id) ? rank.get(item.id)! : Number.MAX_SAFE_INTEGER,
    }))
    .sort((a, b) => a.order - b.order || a.originalIndex - b.originalIndex)
    .map((entry) => entry.item)
}

export function moveFeedItem(
  ids: string[],
  id: string,
  target: 'up' | 'down' | 'top' | number,
): string[] {
  const list = [...ids]
  const index = list.indexOf(id)
  if (index < 0) return list
  const nextIndex =
    target === 'up'
      ? Math.max(0, index - 1)
      : target === 'down'
        ? Math.min(list.length - 1, index + 1)
        : target === 'top'
          ? 0
          : Math.max(0, Math.min(list.length - 1, target))
  if (nextIndex === index) return list
  const [moved] = list.splice(index, 1)
  if (moved !== undefined) list.splice(nextIndex, 0, moved)
  return list
}
