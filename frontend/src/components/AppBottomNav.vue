<template>
  <nav class="bottom-nav" :aria-label="$t('ui.mobile_navigation')">
    <router-link
      to="/library"
      class="bottom-nav-link"
      :class="{ active: isTabActive('library') }"
      :aria-label="$t('ui.library_2')"
      @click="onSelect"
    >
      <div class="bottom-nav-pill" aria-hidden="true">
        <Library :size="20" />
      </div>
      <span>{{ $t('ui.library') }}</span>
    </router-link>

    <router-link
      to="/home"
      class="bottom-nav-link"
      :class="{ active: isTabActive('home') }"
      :aria-label="$t('ui.home')"
      @click="onSelect"
    >
      <div class="bottom-nav-pill" aria-hidden="true">
        <Home :size="20" />
      </div>
      <span>{{ $t('ui.home') }}</span>
    </router-link>

    <router-link
      to="/sources"
      class="bottom-nav-link"
      :class="{ active: isTabActive('explore') }"
      :aria-label="$t('ui.explore')"
      @click="onSelect"
    >
      <div class="bottom-nav-pill" aria-hidden="true">
        <Compass :size="20" />
      </div>
      <span>{{ $t('ui.explore') }}</span>
    </router-link>

    <router-link
      to="/downloads"
      class="bottom-nav-link"
      :class="{ active: isTabActive('downloads') }"
      :aria-label="$t('ui.downloads')"
      @click="onSelect"
    >
      <div class="bottom-nav-pill" aria-hidden="true">
        <Download :size="20" />
        <span v-if="downloadStore.stats.activeCount > 0" class="bottom-nav-badge">
          {{ tx(downloadStore.stats.activeCount) }}
        </span>
      </div>
      <span>{{ $t('ui.queue') }}</span>
    </router-link>

    <router-link
      to="/more"
      class="bottom-nav-link"
      :class="{ active: isTabActive('more') }"
      :aria-label="$t('ui.more')"
      @click="onSelect"
    >
      <div class="bottom-nav-pill" aria-hidden="true">
        <Menu :size="20" />
      </div>
      <span>{{ $t('ui.more') }}</span>
    </router-link>
  </nav>
</template>

<script setup lang="ts">
import { useRoute } from 'vue-router'
import { Compass, Download, Home, Library, Menu } from 'lucide-vue-next'
import { tx } from '@/utils/locale'
import { triggerHaptic } from '@/utils/platform'
import { useDownloadStore } from '@/stores/downloads'

const route = useRoute()
const downloadStore = useDownloadStore()

function isTabActive(tab: string) {
  if (route.meta?.rootTab) return route.meta.rootTab === tab
  if (tab === 'home') return route.path === '/home' || route.path === '/'
  if (tab === 'library') return route.path.startsWith('/library')
  if (tab === 'explore')
    return route.path.startsWith('/sources') || route.path.startsWith('/extensions')
  if (tab === 'downloads') return route.path.startsWith('/downloads')
  if (tab === 'more')
    return (
      route.path.startsWith('/more') ||
      route.path.startsWith('/history') ||
      route.path.startsWith('/settings')
    )
  return false
}

function onSelect() {
  triggerHaptic('selection')
}
</script>
