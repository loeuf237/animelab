<template>
  <div
    class="generic-cover-art"
    :class="[`tone-${toneIndex}`, { 'is-compact': compact }]"
    data-testid="generic-cover-artwork"
    aria-hidden="true"
  >
    <svg class="generic-cover-svg" viewBox="0 0 240 360" preserveAspectRatio="xMidYMid slice">
      <defs>
        <linearGradient :id="`gca-bg-${uid}`" x1="0%" y1="0%" x2="100%" y2="100%">
          <stop offset="0%" stop-color="var(--gca-top)" />
          <stop offset="58%" stop-color="var(--gca-mid)" />
          <stop offset="100%" stop-color="var(--gca-bot)" />
        </linearGradient>
        <radialGradient :id="`gca-glow-${uid}`" cx="50%" cy="34%" r="54%">
          <stop offset="0%" stop-color="var(--gca-glow)" stop-opacity="0.42" />
          <stop offset="100%" stop-color="var(--gca-glow)" stop-opacity="0" />
        </radialGradient>
      </defs>

      <!-- Editorial poster background -->
      <rect width="240" height="360" :fill="`url(#gca-bg-${uid})`" />
      <rect width="240" height="360" :fill="`url(#gca-glow-${uid})`" />

      <!-- Stylized moon & horizon clouds -->
      <circle cx="120" cy="118" r="56" fill="var(--gca-accent)" opacity="0.16" />
      <circle cx="120" cy="118" r="40" fill="var(--gca-accent)" opacity="0.24" />
      <path
        d="M0 244 Q58 214 120 232 T240 220 L240 360 L0 360 Z"
        fill="var(--gca-ridge-1)"
        opacity="0.45"
      />
      <path
        d="M0 278 Q72 248 148 268 T240 256 L240 360 L0 360 Z"
        fill="var(--gca-ridge-2)"
        opacity="0.62"
      />

      <!-- Minimalist cinema play emblem -->
      <g transform="translate(120 118)">
        <circle
          cx="0"
          cy="0"
          r="27"
          fill="var(--gca-badge-bg)"
          stroke="var(--gca-accent)"
          stroke-width="2"
          stroke-opacity="0.72"
        />
        <polygon points="-7,-11 13,0 -7,11" fill="var(--gca-accent)" opacity="0.92" />
      </g>

      <!-- Subtle film-frame corners -->
      <path
        d="M18 32 V18 H32 M208 18 H222 V32 M18 328 V342 H32 M208 342 H222 V328"
        fill="none"
        stroke="var(--gca-accent)"
        stroke-width="2"
        stroke-linecap="round"
        opacity="0.32"
      />
    </svg>

    <span v-if="!compact && monogram" class="generic-cover-monogram">{{ monogram }}</span>
  </div>
</template>

<script setup lang="ts">
import { computed, useId } from 'vue'

const props = defineProps<{
  title?: string | null
  compact?: boolean
}>()

const uid = useId()

const toneIndex = computed(() => {
  const raw = (props.title || '').trim().toLowerCase()
  if (!raw) return 0
  let hash = 0
  for (let i = 0; i < raw.length; i++) {
    hash = (hash * 31 + raw.charCodeAt(i)) >>> 0
  }
  return hash % 5
})

const monogram = computed(() => {
  const cleaned = (props.title || '').replace(/[^\p{L}\p{N}\s]/gu, ' ').trim()
  if (!cleaned) return ''
  const words = cleaned.split(/\s+/).filter(Boolean)
  if (words.length >= 2) {
    return `${words[0][0]}${words[1][0]}`.toUpperCase()
  }
  return cleaned.slice(0, 2).toUpperCase()
})
</script>

<style scoped>
.generic-cover-art {
  --gca-top: #1a2338;
  --gca-mid: #131b2c;
  --gca-bot: #0b111e;
  --gca-glow: #38bdf8;
  --gca-accent: #7dd3fc;
  --gca-ridge-1: #0f172a;
  --gca-ridge-2: #070b14;
  --gca-badge-bg: rgba(11, 17, 30, 0.72);
  position: relative;
  width: 100%;
  height: 100%;
  overflow: hidden;
  display: block;
  user-select: none;
}

.generic-cover-art.tone-1 {
  --gca-top: #261f3d;
  --gca-mid: #1b162e;
  --gca-bot: #0f0c1d;
  --gca-glow: #a78bfa;
  --gca-accent: #c4b5fd;
  --gca-ridge-1: #171226;
  --gca-ridge-2: #0b0816;
}

.generic-cover-art.tone-2 {
  --gca-top: #152d30;
  --gca-mid: #0f2124;
  --gca-bot: #081417;
  --gca-glow: #2dd4bf;
  --gca-accent: #5eead4;
  --gca-ridge-1: #0b1b1e;
  --gca-ridge-2: #061012;
}

.generic-cover-art.tone-3 {
  --gca-top: #34212c;
  --gca-mid: #241620;
  --gca-bot: #140c12;
  --gca-glow: #fb7185;
  --gca-accent: #fda4af;
  --gca-ridge-1: #1d1019;
  --gca-ridge-2: #10080d;
}

.generic-cover-art.tone-4 {
  --gca-top: #2f261b;
  --gca-mid: #211a12;
  --gca-bot: #120e09;
  --gca-glow: #fbbf24;
  --gca-accent: #fcd34d;
  --gca-ridge-1: #1c150e;
  --gca-ridge-2: #0e0a06;
}

:global(:root[data-theme='light']) .generic-cover-art,
:global([data-theme='light']) .generic-cover-art {
  --gca-top: #dce8f8;
  --gca-mid: #cdddf4;
  --gca-bot: #b8cde9;
  --gca-glow: #2563eb;
  --gca-accent: #1d4ed8;
  --gca-ridge-1: #a4bee2;
  --gca-ridge-2: #8aaad6;
  --gca-badge-bg: rgba(255, 255, 255, 0.78);
}

:global(:root[data-theme='light']) .generic-cover-art.tone-1,
:global([data-theme='light']) .generic-cover-art.tone-1 {
  --gca-top: #e7e1fa;
  --gca-mid: #d9cff5;
  --gca-bot: #c6b8ed;
  --gca-glow: #7c3aed;
  --gca-accent: #6d28d9;
  --gca-ridge-1: #b4a3e4;
  --gca-ridge-2: #9c88d8;
}

:global(:root[data-theme='light']) .generic-cover-art.tone-2,
:global([data-theme='light']) .generic-cover-art.tone-2 {
  --gca-top: #d6f1ee;
  --gca-mid: #c1e6e2;
  --gca-bot: #a6d8d2;
  --gca-glow: #0d9488;
  --gca-accent: #0f766e;
  --gca-ridge-1: #8cc9c2;
  --gca-ridge-2: #72b8b0;
}

:global(:root[data-theme='light']) .generic-cover-art.tone-3,
:global([data-theme='light']) .generic-cover-art.tone-3 {
  --gca-top: #f7e1e7;
  --gca-mid: #eed0d9;
  --gca-bot: #e3bac7;
  --gca-glow: #e11d48;
  --gca-accent: #be123c;
  --gca-ridge-1: #d4a4b3;
  --gca-ridge-2: #c48d9f;
}

:global(:root[data-theme='light']) .generic-cover-art.tone-4,
:global([data-theme='light']) .generic-cover-art.tone-4 {
  --gca-top: #f7ecd6;
  --gca-mid: #eedec0;
  --gca-bot: #e2cca4;
  --gca-glow: #d97706;
  --gca-accent: #b45309;
  --gca-ridge-1: #d3b889;
  --gca-ridge-2: #c3a46e;
}

.generic-cover-svg {
  width: 100%;
  height: 100%;
  display: block;
}

.generic-cover-monogram {
  position: absolute;
  top: 10px;
  left: 10px;
  font-size: 0.68rem;
  font-weight: 800;
  letter-spacing: 0.08em;
  padding: 2px 6px;
  border-radius: 6px;
  background: var(--gca-badge-bg);
  color: var(--gca-accent);
  border: 1px solid color-mix(in srgb, var(--gca-accent) 32%, transparent);
}
</style>
