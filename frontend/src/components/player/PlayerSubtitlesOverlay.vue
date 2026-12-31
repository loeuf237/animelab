<template>
  <div
    v-if="formattedCues.length > 0"
    class="subtitles-stage"
    :class="`font-${font}`"
    :style="stageStyle"
    data-testid="player-subtitles-overlay"
    aria-live="off"
  >
    <div v-for="(cue, idx) in formattedCues" :key="idx" class="subtitle-cue-block">
      <span
        v-for="(line, lineIdx) in cue"
        :key="lineIdx"
        class="subtitle-cue-line"
        :style="lineStyle"
      >
        <template v-for="(seg, segIdx) in line" :key="segIdx">
          <em v-if="seg.italic && !seg.bold">{{ seg.text }}</em>
          <strong v-else-if="seg.bold && !seg.italic">{{ seg.text }}</strong>
          <strong v-else-if="seg.bold && seg.italic"
            ><em>{{ seg.text }}</em></strong
          >
          <span v-else>{{ seg.text }}</span>
        </template>
      </span>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import type { SubtitleFont } from '@/utils/playerPreferences'

interface CueSegment {
  text: string
  italic: boolean
  bold: boolean
}

const props = defineProps<{
  cues: string[]
  font: SubtitleFont
  fontSizePx: number
  strokePx: number
  shadowPx: number
  bgOpacity: number
  bottomOffsetPx: number
  maxWidthCss: string
}>()

function stripVttTags(raw: string): CueSegment[][] {
  // Normalize CRLF and <br> tags into lines, strip WebVTT timestamps/class tags safely
  // while preserving <i> and <b> formatting without ever using v-html.
  const normalized = raw
    .replace(/\r\n?/g, '\n')
    .replace(/<br\s*\/?>/gi, '\n')
    .replace(/\{\\[^}]*\}/g, '') // Strip ASS override tags if leaked into VTT

  return normalized
    .split('\n')
    .map((line) => {
      const segments: CueSegment[] = []
      const tokenRe = /(<\/?(?:i|b|u|em|strong|c(?:\.[^>]*)?|v(?:\s+[^>]*)?)>|<[0-9:.]+>)/gi
      let italic = false
      let bold = false
      let lastIndex = 0
      let match: RegExpExecArray | null

      while ((match = tokenRe.exec(line)) !== null) {
        if (match.index > lastIndex) {
          const chunk = line.slice(lastIndex, match.index)
          if (chunk) segments.push({ text: chunk, italic, bold })
        }
        const tag = match[0].toLowerCase()
        if (tag === '<i>' || tag === '<em>') italic = true
        else if (tag === '</i>' || tag === '</em>') italic = false
        else if (tag === '<b>' || tag === '<strong>') bold = true
        else if (tag === '</b>' || tag === '</strong>') bold = false
        lastIndex = tokenRe.lastIndex
      }
      if (lastIndex < line.length) {
        const tail = line.slice(lastIndex)
        if (tail) segments.push({ text: tail, italic, bold })
      }
      return segments
    })
    .filter((segs) => segs.some((s) => s.text.trim().length > 0))
}

const formattedCues = computed(() =>
  props.cues.map((cue) => stripVttTags(cue)).filter((lines) => lines.length > 0),
)

const stageStyle = computed(() => ({
  bottom: `${Math.max(6, Math.round(props.bottomOffsetPx))}px`,
  maxWidth: props.maxWidthCss,
  fontSize: `${props.fontSizePx}px`,
  '--sub-stroke': `${props.strokePx}px`,
  '--sub-shadow': `${props.shadowPx}px`,
}))

const lineStyle = computed(() => {
  const hasBox = props.bgOpacity > 0.01
  const s = props.strokePx
  const sh = props.shadowPx
  // Crisp multi-directional outline + VLC-style drop shadow works identically across
  // WebKitGTK (Linux Desktop), Chromium/Edge, Firefox, Safari, and Android WebView.
  const outlineShadow =
    props.font === 'vlc'
      ? [
          `${-s}px ${-s}px 0 #000`,
          `0 ${-s}px 0 #000`,
          `${s}px ${-s}px 0 #000`,
          `${-s}px 0 0 #000`,
          `${s}px 0 0 #000`,
          `${-s}px ${s}px 0 #000`,
          `0 ${s}px 0 #000`,
          `${s}px ${s}px 0 #000`,
          `0 ${sh}px ${Math.round(sh * 1.8)}px rgba(0, 0, 0, 0.92)`,
        ].join(', ')
      : [
          `0 0 ${Math.max(2, s)}px rgba(0, 0, 0, 0.95)`,
          `${-Math.max(1, s * 0.6)}px ${Math.max(1, s * 0.6)}px 0 rgba(0, 0, 0, 0.85)`,
          `${Math.max(1, s * 0.6)}px ${Math.max(1, s * 0.6)}px 0 rgba(0, 0, 0, 0.85)`,
          `0 ${sh}px ${Math.round(sh * 2.2)}px rgba(0, 0, 0, 0.9)`,
        ].join(', ')

  return {
    backgroundColor: hasBox ? `rgba(8, 11, 20, ${props.bgOpacity})` : 'transparent',
    padding: hasBox ? '0.08em 0.38em' : '0.02em 0.14em',
    borderRadius: hasBox ? '0.18em' : '0',
    textShadow: outlineShadow,
  }
})
</script>

<style scoped>
.subtitles-stage {
  position: absolute;
  left: 50%;
  transform: translateX(-50%);
  z-index: 16;
  width: max-content;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 0.16em;
  text-align: center;
  line-height: 1.24;
  color: #ffffff;
  pointer-events: none;
  user-select: none;
  -webkit-user-select: none;
  transition: bottom 0.18s cubic-bezier(0.22, 1, 0.36, 1);
  text-wrap: balance;
}

.subtitles-stage.font-vlc {
  font-family:
    'AnimeLab VLC', 'DejaVu Sans', 'Liberation Sans', 'Noto Sans', 'Segoe UI', Arial, sans-serif;
  font-weight: 700;
  letter-spacing: 0.005em;
  -webkit-font-smoothing: antialiased;
}

.subtitles-stage.font-clean {
  font-family:
    'Inter',
    'Noto Sans',
    system-ui,
    -apple-system,
    'Segoe UI',
    sans-serif;
  font-weight: 600;
}

.subtitles-stage.font-serif {
  font-family: 'Georgia', 'Noto Serif', 'DejaVu Serif', serif;
  font-weight: 600;
}

.subtitle-cue-block {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 0.08em;
  max-width: 100%;
}

.subtitle-cue-line {
  display: inline-block;
  max-width: 100%;
  white-space: pre-wrap;
  word-break: break-word;
  box-decoration-break: clone;
  -webkit-box-decoration-break: clone;
}
</style>
