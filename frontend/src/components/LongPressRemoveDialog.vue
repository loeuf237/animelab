<template>
  <ConfirmDialog
    :open="Boolean(store.pendingRemove)"
    :title="$t('ui.remove_from_library_confirm_title')"
    :confirm-label="$t('ui.delete')"
    :busy="store.busy"
    danger
    @confirm="store.confirmRemove()"
    @cancel="store.cancelRemove()"
  >
    <p v-if="store.pendingRemove">
      {{ $t('ui.remove_from_library_confirm_body', { p0: store.pendingRemove.title }) }}
    </p>
  </ConfirmDialog>
</template>

<script setup lang="ts">
import ConfirmDialog from '@/components/ConfirmDialog.vue'
import { useLongPressLibraryStore } from '@/stores/longPressLibrary'

const store = useLongPressLibraryStore()
</script>
