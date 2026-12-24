<template>
  <Teleport to="body">
    <div v-if="open" class="m3-sheet-backdrop" role="presentation" @click="close">
      <div
        class="m3-sheet-panel"
        role="dialog"
        aria-modal="true"
        :aria-label="title"
        :style="swipe.swipeStyle.value"
        @click.stop
        @touchstart.passive="swipe.onTouchStart"
        @touchmove.passive="swipe.onTouchMove"
        @touchend="swipe.onTouchEnd"
        @touchcancel="swipe.onTouchCancel"
      >
        <div class="m3-sheet-handle" aria-hidden="true"></div>
        <div class="m3-sheet-header">
          <h3 class="m3-sheet-title">{{ title }}</h3>
          <button type="button" class="icon-button" :aria-label="$t('ui.close')" @click="close">
            <X :size="18" aria-hidden="true" />
          </button>
        </div>

        <div class="m3-sheet-options" role="radiogroup" :aria-label="title">
          <button
            v-for="opt in options"
            :key="opt.value"
            type="button"
            class="m3-sheet-option"
            :class="{ selected: opt.value === modelValue }"
            role="radio"
            :aria-checked="opt.value === modelValue"
            @click="choose(opt.value)"
          >
            <span class="m3-sheet-option-text">
              <span class="m3-sheet-option-label">{{ opt.label }}</span>
              <small v-if="opt.description" class="m3-sheet-option-desc">
                {{ opt.description }}
              </small>
            </span>
            <Check
              v-if="opt.value === modelValue"
              :size="18"
              class="m3-sheet-check"
              aria-hidden="true"
            />
          </button>
        </div>

        <div v-if="footerLink" class="m3-sheet-footer">
          <a
            :href="footerLink.href"
            target="_blank"
            rel="noopener noreferrer"
            class="m3-sheet-footer-link"
          >
            <span>{{ footerLink.label }}</span>
            <ExternalLink :size="14" aria-hidden="true" />
          </a>
        </div>
      </div>
    </div>
  </Teleport>
</template>

<script setup lang="ts">
import { onMounted, onUnmounted } from 'vue'
import { Check, ExternalLink, X } from 'lucide-vue-next'
import { useSwipeDismiss } from '@/utils/swipeDismiss'

export interface MobileSheetOption {
  value: string
  label: string
  description?: string
}

const props = defineProps<{
  open: boolean
  title: string
  modelValue: string
  options: MobileSheetOption[]
  footerLink?: { label: string; href: string }
}>()

const emit = defineEmits<{
  (e: 'update:open', value: boolean): void
  (e: 'select', value: string): void
}>()

function close() {
  emit('update:open', false)
}
const swipe = useSwipeDismiss(close)

function choose(val: string) {
  emit('select', val)
  emit('update:open', false)
}

function onKeydown(event: KeyboardEvent) {
  if (props.open && event.key === 'Escape') {
    close()
  }
}

onMounted(() => {
  window.addEventListener('keydown', onKeydown)
})

onUnmounted(() => {
  window.removeEventListener('keydown', onKeydown)
})
</script>

<style scoped>
.m3-sheet-backdrop {
  position: fixed;
  inset: 0;
  z-index: 1200;
  background: rgba(0, 0, 0, 0.58);
  display: flex;
  align-items: flex-end;
  justify-content: center;
}

.m3-sheet-panel {
  width: 100%;
  max-width: 560px;
  max-height: min(78dvh, 620px);
  background: var(--panel);
  color: var(--text);
  border-top: 1px solid var(--line-strong);
  border-radius: 24px 24px 0 0;
  display: flex;
  flex-direction: column;
  overflow: hidden;
  padding-bottom: max(12px, env(safe-area-inset-bottom, 0px));
  box-shadow: 0 -12px 36px rgba(0, 0, 0, 0.36);
  animation: m3SheetSlideUp 0.2s cubic-bezier(0.16, 1, 0.3, 1);
}

@media (min-width: 769px) {
  .m3-sheet-backdrop {
    align-items: center;
    padding: 20px;
  }

  .m3-sheet-panel {
    border-radius: 20px;
    border: 1px solid var(--line-strong);
  }

  .m3-sheet-handle {
    display: none;
  }
}

.m3-sheet-handle {
  width: 36px;
  height: 4px;
  border-radius: 999px;
  background: var(--line-strong);
  margin: 10px auto 4px;
  flex-shrink: 0;
}

.m3-sheet-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 6px 12px 10px 20px;
  border-bottom: 1px solid var(--line);
}

.m3-sheet-title {
  margin: 0;
  font-size: 16px;
  font-weight: 700;
  color: var(--text);
}

.m3-sheet-options {
  flex: 1;
  overflow-y: auto;
}

.m3-sheet-option {
  width: 100%;
  min-height: 54px;
  padding: 12px 20px;
  border: 0;
  background: transparent;
  color: var(--text);
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  text-align: left;
  cursor: pointer;
  transition: background var(--transition);
}

.m3-sheet-option:hover {
  background: var(--panel-subtle);
}

.m3-sheet-option.selected {
  background: var(--accent-container);
  color: var(--on-accent-container);
}

.m3-sheet-option-text {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}

.m3-sheet-option-label {
  font-size: 15px;
  font-weight: 600;
}

.m3-sheet-option-desc {
  font-size: 12.5px;
  color: var(--muted);
}

.m3-sheet-option.selected .m3-sheet-option-desc {
  color: var(--on-accent-container);
  opacity: 0.85;
}

.m3-sheet-check {
  color: var(--accent);
  flex-shrink: 0;
}

.m3-sheet-footer {
  padding: 12px 20px 4px;
  border-top: 1px solid var(--line);
  display: flex;
  align-items: center;
  justify-content: flex-start;
}

.m3-sheet-footer-link {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 13px;
  font-weight: 600;
  color: var(--accent);
  text-decoration: none;
}

@keyframes m3SheetSlideUp {
  from {
    opacity: 0;
    transform: translateY(24px);
  }
  to {
    opacity: 1;
    transform: translateY(0);
  }
}

@media (prefers-reduced-motion: reduce) {
  .m3-sheet-panel {
    animation: none;
  }
}
</style>
