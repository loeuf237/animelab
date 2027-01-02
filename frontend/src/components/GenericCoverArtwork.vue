<template>
  <div
    class="generic-cover-art"
    :class="{ 'is-compact': compact }"
    data-testid="generic-cover-artwork"
    aria-hidden="true"
  >
    <svg
      class="generic-cover-icon"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      stroke-width="1.5"
      stroke-linecap="round"
      stroke-linejoin="round"
    >
      <rect x="2.75" y="4.75" width="18.5" height="14.5" rx="2.75" />
      <path
        d="M7.25 4.75v14.5M16.75 4.75v14.5M2.75 9.5h4.5M2.75 14.5h4.5M16.75 9.5h4.5M16.75 14.5h4.5"
      />
      <polygon
        points="10.5,9.5 14.75,12 10.5,14.5"
        fill="currentColor"
        stroke="none"
        opacity="0.65"
      />
    </svg>
  </div>
</template>

<script setup lang="ts">
defineProps<{
  title?: string | null
  compact?: boolean
}>()
</script>

<style scoped>
.generic-cover-art {
  position: relative;
  width: 100%;
  height: 100%;
  overflow: hidden;
  display: flex;
  align-items: center;
  justify-content: center;
  user-select: none;
  background: linear-gradient(180deg, var(--surface-2, #181c20) 0%, var(--surface-1, #121518) 100%);
  color: var(--muted, #8a95a0);
}

:global(:root[data-theme='light']) .generic-cover-art,
:global([data-theme='light']) .generic-cover-art {
  background: linear-gradient(180deg, #eef1f4 0%, #e4e8ed 100%);
  color: #6b7682;
}

.generic-cover-icon {
  width: 34%;
  max-width: 44px;
  min-width: 24px;
  height: auto;
  opacity: 0.42;
}

.generic-cover-art.is-compact .generic-cover-icon {
  width: 48%;
  max-width: 24px;
  min-width: 18px;
}
</style>
