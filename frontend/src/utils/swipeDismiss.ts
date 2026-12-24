import { computed, ref } from 'vue'

export interface SwipeDismissOptions {
  threshold?: number
  flickVelocity?: number
}

/**
 * Smooth downward swipe-to-dismiss gesture for mobile/Android bottom sheets,
 * dialogs, modals and drawers. Automatically ignores drags when an inner
 * scrollable container is not scrolled to the top (`scrollTop > 0`).
 */
export function useSwipeDismiss(onClose: () => void, options: SwipeDismissOptions = {}) {
  const threshold = options.threshold ?? 72
  const flickVelocity = options.flickVelocity ?? 0.65

  const dragOffset = ref(0)
  const isDragging = ref(false)
  let startY = 0
  let startX = 0
  let startTime = 0
  let tracking = false
  let lockedAxis: 'none' | 'vertical' | 'horizontal' = 'none'

  function hasScrolledAncestor(target: EventTarget | null, boundary: EventTarget | null): boolean {
    let el = target instanceof HTMLElement ? target : null
    const stop = boundary instanceof HTMLElement ? boundary : null
    while (el && el !== stop) {
      if (el.scrollTop > 2) return true
      el = el.parentElement
    }
    if (stop && stop.scrollTop > 2) return true
    return false
  }

  function onTouchStart(event: TouchEvent) {
    if (event.touches.length !== 1) {
      reset()
      return
    }
    const touch = event.touches[0]
    if (!touch) return
    if (hasScrolledAncestor(event.target, event.currentTarget)) {
      tracking = false
      return
    }
    tracking = true
    lockedAxis = 'none'
    startY = touch.clientY
    startX = touch.clientX
    startTime = Date.now()
    dragOffset.value = 0
    isDragging.value = false
  }

  function onTouchMove(event: TouchEvent) {
    if (!tracking || event.touches.length !== 1) return
    const touch = event.touches[0]
    if (!touch) return
    const dy = touch.clientY - startY
    const dx = touch.clientX - startX
    if (lockedAxis === 'none') {
      if (Math.abs(dy) < 6 && Math.abs(dx) < 6) return
      if (Math.abs(dx) > Math.abs(dy) || dy < 0) {
        lockedAxis = 'horizontal'
        tracking = false
        return
      }
      lockedAxis = 'vertical'
    }
    if (dy > 0) {
      isDragging.value = true
      dragOffset.value = dy
    } else {
      dragOffset.value = 0
    }
  }

  function onTouchEnd() {
    if (!tracking && !isDragging.value) return
    const dy = dragOffset.value
    const dt = Math.max(1, Date.now() - startTime)
    const velocity = dy / dt
    reset()
    if (dy > threshold || (dy > 32 && velocity > flickVelocity)) {
      onClose()
    }
  }

  function reset() {
    tracking = false
    lockedAxis = 'none'
    isDragging.value = false
    dragOffset.value = 0
  }

  const swipeStyle = computed(() => {
    if (dragOffset.value <= 0) return undefined
    const opacity = Math.max(0.55, 1 - dragOffset.value / 420)
    return {
      transform: `translateY(${Math.round(dragOffset.value)}px)`,
      opacity: String(opacity),
      transition: isDragging.value ? 'none' : 'transform 0.18s ease, opacity 0.18s ease',
    }
  })

  return {
    dragOffset,
    isDragging,
    swipeStyle,
    onTouchStart,
    onTouchMove,
    onTouchEnd,
    onTouchCancel: reset,
  }
}
