const dynamicProxiedHosts = new Set<string>()

export function registerProxiedHosts(hosts: Iterable<string | null | undefined>): void {
  for (const raw of hosts) {
    const clean = String(raw || '')
      .trim()
      .toLowerCase()
      .replace(/^\.+/, '')
    if (!clean) continue
    if (clean.includes('://')) {
      try {
        const parsedHost = new URL(clean).hostname.toLowerCase()
        if (parsedHost) dynamicProxiedHosts.add(parsedHost)
      } catch {
        /* ignore malformed URL */
      }
    } else {
      dynamicProxiedHosts.add(clean)
    }
  }
}

export function clearProxiedHosts(): void {
  dynamicProxiedHosts.clear()
}

export function isRemoteHttpUrl(url?: string | null): boolean {
  const trimmed = (url || '').trim()
  return /^https?:\/\//i.test(trimmed)
}

export function proxyImageUrl(url?: string | null): string {
  const trimmed = (url || '').trim()
  if (!trimmed) return ''
  if (trimmed.startsWith('/api/media/image-proxy')) return trimmed
  if (!isRemoteHttpUrl(trimmed)) return trimmed
  return `/api/media/image-proxy?url=${encodeURIComponent(trimmed)}`
}

export function needsImageProxy(url?: string | null): boolean {
  if (!isRemoteHttpUrl(url)) return false
  try {
    const host = new URL((url || '').trim()).hostname.toLowerCase()
    for (const domain of dynamicProxiedHosts) {
      if (host === domain || host.endsWith('.' + domain)) return true
    }
    return false
  } catch {
    return false
  }
}

export function resolveImageUrl(url?: string | null): string {
  const trimmed = (url || '').trim()
  if (!trimmed) return ''
  if (trimmed.startsWith('/api/media/image-proxy')) return trimmed
  return needsImageProxy(trimmed) ? proxyImageUrl(trimmed) : trimmed
}

export function canFallbackToImageProxy(
  rawUrl?: string | null,
  currentSrc?: string | null,
): boolean {
  return isRemoteHttpUrl(rawUrl) && !(currentSrc || '').trim().startsWith('/api/media/image-proxy')
}

export function siteFaviconUrl(siteUrl?: string | null): string {
  const trimmed = (siteUrl || '').trim()
  if (!isRemoteHttpUrl(trimmed)) return ''
  try {
    const host = new URL(trimmed).hostname.toLowerCase()
    if (!host || host === 'localhost' || host.endsWith('.local')) return ''
    return `https://www.google.com/s2/favicons?domain=${encodeURIComponent(host)}&sz=64`
  } catch {
    return ''
  }
}
