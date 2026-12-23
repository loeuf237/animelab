import { onActivated, onDeactivated, onMounted, onUnmounted } from 'vue'

type RefreshHandler = () => void | Promise<unknown>

const stack: RefreshHandler[] = []

function pushHandler(handler: RefreshHandler) {
  const idx = stack.indexOf(handler)
  if (idx !== -1) stack.splice(idx, 1)
  stack.push(handler)
}

function removeHandler(handler: RefreshHandler) {
  const idx = stack.indexOf(handler)
  if (idx !== -1) stack.splice(idx, 1)
}

/**
 * Register a view-specific refresh handler for Android Pull-to-Refresh.
 * Works cleanly with both normal routes and <KeepAlive> cached views.
 */
export function usePullToRefresh(handler: RefreshHandler) {
  onMounted(() => pushHandler(handler))
  onActivated(() => pushHandler(handler))
  onDeactivated(() => removeHandler(handler))
  onUnmounted(() => removeHandler(handler))
}

export async function triggerActivePullRefresh(): Promise<void> {
  const current = stack[stack.length - 1]
  if (current) {
    await Promise.resolve(current())
  }
}
