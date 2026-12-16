<template>
  <section class="settings-card-pro diagnostics-card">
    <h2>{{ $t('ui.diagnostics') }}</h2>
    <p>
      {{ $t('ui.export_recent_events_and_operation_timings_to_in') }}
    </p>
    <div class="diagnostics-actions">
      <button type="button" class="btn btn-primary" :disabled="busy" @click="download">
        <Download :size="15" aria-hidden="true" />
        <span>{{ busy ? $t('ui.exporting') : $t('ui.export_diagnostics') }}</span>
      </button>
      <button type="button" class="btn btn-secondary" :disabled="busy" @click="copySummary">
        <Copy :size="15" aria-hidden="true" />
        <span>{{ $t('ui.copy_summary') }}</span>
      </button>
      <a
        class="btn btn-secondary diagnostics-report-link"
        href="https://github.com/loeuf237/animelab/issues/new/choose"
        target="_blank"
        rel="noopener noreferrer"
      >
        <Bug :size="15" aria-hidden="true" />
        <span>{{ $t('ui.report_a_bug') }}</span>
      </a>
    </div>
    <p v-if="message" role="status" class="diagnostics-status">{{ message }}</p>
  </section>
</template>
<script setup lang="ts">
import { ref } from 'vue'
import { Bug, Copy, Download } from 'lucide-vue-next'
import { api } from '@/api/client'

import { exportNativeDiagnostics, platformOs, platformRuntime } from '@/utils/platform'
import { useI18n } from 'vue-i18n'

const { t } = useI18n()
const busy = ref(false),
  message = ref('')

async function download() {
  busy.value = true
  message.value = ''
  let url: string | null = null
  try {
    const report = await api.getDiagnostics()
    const payload = JSON.stringify(report, null, 2)
    const nativePath = exportNativeDiagnostics(payload)
    if (nativePath) {
      message.value = t('ui.diagnostics_saved_to', { p0: nativePath })
      return
    }
    url = URL.createObjectURL(new Blob([payload], { type: 'application/json' }))
    const link = document.createElement('a')
    link.href = url
    link.download = 'animelab-diagnostics.json'
    document.body.appendChild(link)
    link.click()
    link.remove()
    message.value = t('ui.diagnostics_exported')
  } catch {
    message.value = t('ui.unable_to_export_diagnostics_open_animelab_on_th')
  } finally {
    busy.value = false
    if (url) setTimeout(() => URL.revokeObjectURL(url!), 1000)
  }
}

async function copySummary() {
  busy.value = true
  message.value = ''
  try {
    const report = await api.getDiagnostics()
    const events = Array.isArray(report.events) ? report.events : []
    const lastCrash =
      report.lastCrash && typeof report.lastCrash === 'object' ? report.lastCrash : null
    const summaryLines = [
      `AnimeLab ${String(report.applicationVersion || '?')} (${platformRuntime.value}/${platformOs.value})`,
      `Erreurs récentes : ${String(report.recentErrorCount ?? 0)}`,
      `Événements : ${events.length}`,
      lastCrash
        ? `Dernier incident : ${String((lastCrash as Record<string, unknown>).kind || '')} — ${String((lastCrash as Record<string, unknown>).exception || '')}`
        : 'Dernier incident : aucun',
    ]
    await navigator.clipboard.writeText(summaryLines.join('\n'))
    message.value = t('ui.summary_copied_to_clipboard')
  } catch {
    message.value = t('ui.could_not_copy_summary')
  } finally {
    busy.value = false
  }
}
</script>

<style scoped>
.diagnostics-card {
  padding: 24px;
}
.diagnostics-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  align-items: center;
  margin-top: 12px;
}
.diagnostics-report-link {
  text-decoration: none;
}
.diagnostics-status {
  margin-top: 12px;
  font-size: 0.9rem;
  color: var(--muted);
}
@media (max-width: 768px) {
  .diagnostics-card {
    padding: 14px;
  }
}
</style>
