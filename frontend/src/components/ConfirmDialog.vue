<template>
  <Teleport to="body">
    <div v-if="open" class="dialog-overlay" @click.self="cancel" @keydown="onKeyDown">
      <section
        ref="dialog"
        class="confirmation-dialog"
        role="dialog"
        aria-modal="true"
        :aria-labelledby="titleId"
        tabindex="-1"
        :style="sheetDragStyle"
        @touchstart.passive="onTouchStart"
        @touchmove="onTouchMove"
        @touchend="onTouchEnd"
        @touchcancel="onTouchEnd"
      >
        <h2 :id="titleId">{{ tx(title) }}</h2>
        <div class="confirmation-body"><slot /></div>
        <div class="confirmation-actions">
          <button ref="cancelButton" type="button" class="btn" :disabled="busy" @click="cancel">
            {{ $t('ui.cancel') }}
          </button>
          <button
            type="button"
            class="btn"
            :class="danger ? 'btn-danger' : 'btn-primary'"
            :disabled="busy || confirmDisabled"
            @click="$emit('confirm')"
          >
            {{ busy ? $t('ui.working_2') : tx(confirmLabel) }}
          </button>
        </div>
      </section>
    </div>
  </Teleport>
</template>
<script setup lang="ts">
import { tx } from '@/utils/locale'
import { computed, ref, watch, nextTick, onUnmounted, useId } from 'vue'
const props = withDefaults(
  defineProps<{
    open: boolean
    title: string
    confirmLabel?: string
    busy?: boolean
    confirmDisabled?: boolean
    danger?: boolean
  }>(),
  { confirmLabel: 'Confirmer' },
)
const emit = defineEmits<{ (event: 'cancel'): void; (event: 'confirm'): void }>()
const dialog = ref<HTMLElement | null>(null),
  cancelButton = ref<HTMLButtonElement | null>(null)
const titleId = useId()
const dragY = ref(0)
const isDragging = ref(false)
let dragStartY: number | null = null
let dragStartX: number | null = null

const sheetDragStyle = computed(() => {
  if (dragY.value <= 0 && !isDragging.value) return undefined
  return {
    transform: `translateY(${Math.max(0, dragY.value)}px)`,
    transition: isDragging.value ? 'none' : 'transform 0.2s ease',
  }
})

function onTouchStart(event: TouchEvent) {
  if (props.busy || event.touches.length !== 1) return
  if (dialog.value && dialog.value.scrollTop > 0) {
    dragStartY = null
    return
  }
  const touch = event.touches[0]!
  dragStartY = touch.clientY
  dragStartX = touch.clientX
  isDragging.value = false
}

function onTouchMove(event: TouchEvent) {
  if (dragStartY === null || event.touches.length !== 1) return
  const touch = event.touches[0]!
  const dy = touch.clientY - dragStartY
  const dx = Math.abs(touch.clientX - (dragStartX ?? touch.clientX))
  if (dy <= 0) {
    dragY.value = 0
    return
  }
  if (!isDragging.value && dx > dy) {
    dragStartY = null
    return
  }
  isDragging.value = true
  dragY.value = dy
  if (event.cancelable) event.preventDefault()
}

function onTouchEnd() {
  if (dragStartY === null) return
  const finalY = dragY.value
  dragStartY = null
  dragStartX = null
  isDragging.value = false
  if (finalY >= 72 && !props.busy) {
    dragY.value = 0
    cancel()
  } else {
    dragY.value = 0
  }
}
let returnFocus: HTMLElement | null = null
let previousOverflow = ''
let appRoot: HTMLElement | null = null
let previousInert = false
function restore() {
  if (appRoot) appRoot.inert = previousInert
  document.body.style.overflow = previousOverflow
  if (returnFocus?.isConnected) returnFocus.focus()
  returnFocus = null
}
watch(
  () => props.open,
  async (open) => {
    if (open) {
      returnFocus = document.activeElement as HTMLElement
      appRoot = document.getElementById('app')
      previousInert = appRoot?.inert || false
      if (appRoot) appRoot.inert = true
      previousOverflow = document.body.style.overflow
      document.body.style.overflow = 'hidden'
      await nextTick()
      cancelButton.value?.focus()
    } else restore()
  },
  { immediate: true },
)
onUnmounted(() => {
  if (props.open) restore()
})
function cancel() {
  if (!props.busy) emit('cancel')
}
function onKeyDown(event: KeyboardEvent) {
  if (event.key === 'Escape') {
    event.stopPropagation()
    event.preventDefault()
    cancel()
  }
  if (event.key !== 'Tab') return
  const targets = [
    ...dialog.value!.querySelectorAll<HTMLElement>(
      'button:not(:disabled), a[href], input:not(:disabled), select:not(:disabled)',
    ),
  ]
  const first = targets[0],
    last = targets[targets.length - 1]
  if (!first) {
    event.preventDefault()
    dialog.value?.focus()
  } else if (
    event.shiftKey &&
    (document.activeElement === first || document.activeElement === dialog.value)
  ) {
    event.preventDefault()
    last?.focus()
  } else if (!event.shiftKey && document.activeElement === last) {
    event.preventDefault()
    first.focus()
  }
}
</script>
