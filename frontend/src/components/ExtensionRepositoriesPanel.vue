<template>
  <section v-if="repositories.length" class="repositories">
    <h2>{{ $t('ui.extension_repositories') }}</h2>
    <p>{{ $t('ui.repositories_coexist_cleanly_disabling_one_does') }}</p>
    <article v-for="repository in repositories" :key="repository.id">
      <label>
        <input
          type="checkbox"
          :checked="!!repository.is_active"
          :disabled="busy"
          @change="toggle(repository.id, ($event.target as HTMLInputElement).checked)"
        />
        {{ repository.name }}
      </label>
      <p>{{ repository.url }}</p>
      <p v-if="repository.last_error" role="alert">
        {{ $t('ui.last_refresh_failed') }} {{ repository.last_error }}
      </p>
      <div v-if="repository.pending_signing_key">
        <p>
          {{ $t('ui.the_advertised_signer_changed_new_installations') }}
        </p>
        <p>{{ repository.signing_key }} → {{ repository.pending_signing_key }}</p>
        <button class="btn btn-secondary" :disabled="busy" @click="approve(repository)">
          {{ $t('ui.review_and_approve_new_key') }}
        </button>
      </div>
    </article>
    <p v-if="error" role="alert">{{ error }}</p>
    <ConfirmDialog
      :open="Boolean(pendingApproval)"
      :title="$t('ui.approve_this_repository_signer_change')"
      :confirm-label="$t('ui.approve')"
      :busy="busy"
      @cancel="pendingApproval = null"
      @confirm="confirmApprove"
    >
      <template v-if="pendingApproval">
        <p>
          <strong>{{ pendingApproval.name }}</strong>
        </p>
        <p>{{ pendingApproval.signing_key }} → {{ pendingApproval.pending_signing_key }}</p>
      </template>
    </ConfirmDialog>
  </section>
</template>
<script setup lang="ts">
import { onMounted, ref } from 'vue'
import ConfirmDialog from '@/components/ConfirmDialog.vue'
import { api } from '@/api/client'

import type { ExtensionRepository } from '@/types/api'
import { useI18n } from 'vue-i18n'

const { t } = useI18n()
const emit = defineEmits<{ changed: [] }>()
const repositories = ref<ExtensionRepository[]>([])
const busy = ref(false),
  error = ref('')
const pendingApproval = ref<ExtensionRepository | null>(null)
async function reload() {
  repositories.value = (await api.extensionRepositories()).repositories.filter((r) =>
    /^https?:/.test(r.url),
  )
}
async function toggle(id: number, enabled: boolean) {
  busy.value = true
  error.value = ''
  try {
    await api.setExtensionRepository(id, enabled)
    await reload()
    emit('changed')
  } catch (failure) {
    error.value = failure instanceof Error ? failure.message : t('ui.operation_failed')
  } finally {
    busy.value = false
  }
}
function approve(repository: ExtensionRepository) {
  if (!repository.pending_signing_key) return
  pendingApproval.value = repository
}

async function confirmApprove() {
  const repository = pendingApproval.value
  const key = repository?.pending_signing_key
  if (!repository || !key) return
  busy.value = true
  try {
    await api.approveExtensionRepositoryKey(repository.id, key)
    pendingApproval.value = null
    await reload()
    emit('changed')
  } catch (failure) {
    error.value = failure instanceof Error ? failure.message : t('ui.operation_failed')
  } finally {
    busy.value = false
  }
}
onMounted(() => {
  void reload().catch(() => {
    repositories.value = []
  })
})
defineExpose({ reload })
</script>
<style scoped>
.repositories {
  border: 1px solid var(--border-color, #666);
  border-radius: 14px;
  padding: 1.25rem;
  margin-bottom: 1.5rem;
}
article {
  padding: 0.75rem 0;
  border-top: 1px solid var(--border-color, #666);
}
p {
  overflow-wrap: anywhere;
}
</style>
