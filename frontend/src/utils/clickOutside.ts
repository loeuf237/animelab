import { onDeactivated, onMounted, onUnmounted, watch, type Ref } from 'vue'

type TargetRef = Ref<HTMLElement | null | undefined>

export interface ClickOutsideOptions {
  /** Also close the popover/menu when pressing Escape (default: true). */
  closeOnEscape?: boolean
  /** Also close when a keep-alive view is deactivated (default: true). */
  closeOnDeactivate?: boolean
}

/**
 * Dismiss a floating menu, dropdown, or popover when the user clicks/taps
 * anywhere outside its trigger+panel wrapper or presses Escape.
 *
 * Uses capture-phase `pointerdown` so clicks inside sibling controls that call
 * `@click.stop` still reliably close open menus.
 */
export function useClickOutside(
  targets: TargetRef | TargetRef[],
  isOpen: Ref<boolean>,
  onClose: () => void,
  options: ClickOutsideOptions = {},
) {
  const { closeOnEscape = true, closeOnDeactivate = true } = options
  const targetList = Array.isArray(targets) ? targets : [targets]
  let attached = false

  function isInsideTargets(node: Node | null): boolean {
    if (!node) return false
    return targetList.some((refEl) => {
      const el = refEl.value
      return Boolean(el && el.contains(node))
    })
  }

  function handlePointerDown(event: Event) {
    if (!isOpen.value) return
    const target = event.target as Node | null
    if (!isInsideTargets(target)) {
      onClose()
    }
  }

  function handleKeyDown(event: KeyboardEvent) {
    if (!isOpen.value) return
    if (closeOnEscape && event.key === 'Escape') {
      onClose()
    }
  }

  function attach() {
    if (attached || typeof document === 'undefined') return
    document.addEventListener('pointerdown', handlePointerDown, true)
    if (closeOnEscape) {
      document.addEventListener('keydown', handleKeyDown)
    }
    attached = true
  }

  function detach() {
    if (!attached || typeof document === 'undefined') return
    document.removeEventListener('pointerdown', handlePointerDown, true)
    if (closeOnEscape) {
      document.removeEventListener('keydown', handleKeyDown)
    }
    attached = false
  }

  watch(
    isOpen,
    (open) => {
      if (open) attach()
      else detach()
    },
    { immediate: true },
  )

  onMounted(() => {
    if (isOpen.value) attach()
  })

  onDeactivated(() => {
    if (closeOnDeactivate && isOpen.value) {
      onClose()
    }
    detach()
  })

  onUnmounted(() => {
    detach()
  })
}

/**
 * Close a modal/bottom-sheet when pressing Escape while open.
 */
export function useEscapeKey(isOpen: Ref<boolean>, onClose: () => void) {
  let attached = false

  function handleKeyDown(event: KeyboardEvent) {
    if (isOpen.value && event.key === 'Escape') {
      onClose()
    }
  }

  function attach() {
    if (attached || typeof document === 'undefined') return
    document.addEventListener('keydown', handleKeyDown)
    attached = true
  }

  function detach() {
    if (!attached || typeof document === 'undefined') return
    document.removeEventListener('keydown', handleKeyDown)
    attached = false
  }

  watch(
    isOpen,
    (open) => {
      if (open) attach()
      else detach()
    },
    { immediate: true },
  )

  onDeactivated(() => {
    detach()
  })

  onUnmounted(() => {
    detach()
  })
}
