/**
 * Viewport-aware, bandwidth-adaptive image loading queue.
 * Bounds simultaneous remote poster fetches so slow connections (e.g. 10 KB/s)
 * remain responsive for API calls and render visible covers smoothly.
 */
import { platformRuntime } from '@/utils/platform'

type Waiter = () => void

let activeCount = 0
const queue: Waiter[] = []

interface NetworkInformationLike {
  saveData?: boolean
  effectiveType?: string
  downlink?: number
}

export function getImageLoadConcurrency(): number {
  if (typeof navigator !== 'undefined') {
    const conn = (navigator as Navigator & { connection?: NetworkInformationLike }).connection
    if (conn) {
      if (
        conn.saveData ||
        conn.effectiveType === 'slow-2g' ||
        conn.effectiveType === '2g' ||
        conn.effectiveType === '3g' ||
        (typeof conn.downlink === 'number' && conn.downlink < 0.5)
      ) {
        return 2
      }
    }
  }
  return platformRuntime.value === 'android' ? 2 : 4
}

export function acquireImageSlot(): Promise<() => void> {
  const limit = getImageLoadConcurrency()
  if (activeCount < limit) {
    activeCount += 1
    let released = false
    return Promise.resolve(() => {
      if (released) return
      released = true
      activeCount = Math.max(0, activeCount - 1)
      const next = queue.shift()
      if (next) next()
    })
  }
  return new Promise((resolve) => {
    const grant = () => {
      activeCount += 1
      let released = false
      resolve(() => {
        if (released) return
        released = true
        activeCount = Math.max(0, activeCount - 1)
        const next = queue.shift()
        if (next) next()
      })
    }
    queue.push(grant)
  })
}
