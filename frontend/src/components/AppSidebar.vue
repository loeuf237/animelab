<template>
  <aside class="app-sidebar" :aria-label="$t('ui.primary_navigation')">
    <div class="sidebar-top-row">
      <router-link to="/library" class="brand-mark" aria-label="AnimeLab">
        <span class="brand-icon">
          <img :src="brandIcon" :alt="$t('ui.animelab_logo')" class="brand-logo-img" />
        </span>
        <span class="brand-name">Anime<span>Lab</span></span>
      </router-link>

      <button
        type="button"
        class="sidebar-collapse-btn"
        :aria-label="collapsed ? $t('ui.expand_sidebar') : $t('ui.collapse_sidebar')"
        :title="collapsed ? $t('ui.expand_sidebar') : $t('ui.collapse_sidebar')"
        :aria-pressed="collapsed"
        @click="toggleCollapse"
      >
        <PanelLeftOpen v-if="collapsed" :size="18" aria-hidden="true" />
        <PanelLeftClose v-else :size="18" aria-hidden="true" />
      </button>
    </div>

    <div class="sidebar-menu">
      <div class="sidebar-group">
        <span class="sidebar-group-label">{{ $t('ui.main') }}</span>
        <router-link
          to="/library"
          :aria-label="$t('ui.library_2')"
          :title="$t('ui.library_2')"
          class="side-link"
          active-class="active"
        >
          <Library :size="19" aria-hidden="true" />
          <span>{{ $t('nav_library') }}</span>
        </router-link>

        <router-link
          to="/home"
          :aria-label="$t('ui.home')"
          :title="$t('ui.home')"
          class="side-link"
          active-class="active"
        >
          <Rss :size="19" aria-hidden="true" />
          <span>{{ $t('nav_home') }}</span>
        </router-link>

        <router-link
          to="/history"
          :aria-label="$t('ui.history')"
          :title="$t('ui.history')"
          class="side-link"
          active-class="active"
        >
          <History :size="19" aria-hidden="true" />
          <span>{{ $t('nav_history') }}</span>
        </router-link>
      </div>

      <div class="sidebar-group">
        <span class="sidebar-group-label">{{ $t('ui.discovery') }}</span>
        <router-link
          to="/sources"
          aria-label="Sources"
          :title="$t('ui.sources')"
          class="side-link"
          active-class="active"
        >
          <Compass :size="19" aria-hidden="true" />
          <span>Sources</span>
        </router-link>

        <router-link
          to="/extensions"
          aria-label="Extensions"
          :title="$t('ui.extensions')"
          class="side-link"
          active-class="active"
        >
          <Puzzle :size="19" aria-hidden="true" />
          <span>{{ $t('nav_extensions') }}</span>
        </router-link>
      </div>

      <div class="sidebar-group">
        <span class="sidebar-group-label">{{ $t('ui.application') }}</span>
        <router-link
          to="/downloads"
          :aria-label="$t('ui.downloads')"
          :title="$t('ui.downloads')"
          class="side-link"
          active-class="active"
        >
          <Download :size="19" aria-hidden="true" />
          <span>{{ $t('nav_downloads') }}</span>
          <span v-if="downloadStore.stats.activeCount > 0" class="side-badge">
            {{ downloadStore.stats.activeCount }}
          </span>
        </router-link>

        <router-link
          to="/settings"
          :aria-label="$t('ui.settings')"
          :title="$t('ui.settings')"
          class="side-link"
          active-class="active"
        >
          <Settings :size="19" aria-hidden="true" />
          <span>{{ $t('nav_settings') }}</span>
        </router-link>

        <a
          href="https://getanimelab.pages.dev"
          target="_blank"
          rel="noopener noreferrer"
          :aria-label="$t('ui.help')"
          :title="$t('ui.help')"
          class="side-link"
          data-testid="sidebar-help-link"
        >
          <HelpCircle :size="19" aria-hidden="true" />
          <span>{{ $t('ui.help') }}</span>
        </a>

        <a
          href="https://paypal.me/viny237"
          target="_blank"
          rel="noopener noreferrer"
          :aria-label="$t('ui.support_animelab')"
          :title="$t('ui.support_animelab')"
          class="side-link side-link-sponsor"
          data-testid="sidebar-support-btn"
        >
          <Heart :size="19" class="side-sponsor-heart" aria-hidden="true" />
          <span>{{ $t('ui.support_animelab') }}</span>
        </a>
      </div>
    </div>
  </aside>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import {
  Compass,
  Download,
  Heart,
  HelpCircle,
  History,
  Library,
  PanelLeftClose,
  PanelLeftOpen,
  Puzzle,
  Rss,
  Settings,
} from 'lucide-vue-next'
import brandIcon from '@/assets/brand-icon.png'
import { readPreference, writePreference } from '@/utils/locale'
import { useDownloadStore } from '@/stores/downloads'

const downloadStore = useDownloadStore()

const collapsed = ref(readPreference('sidebar_collapsed') === '1')

function applyCollapsed(state: boolean) {
  if (typeof document !== 'undefined') {
    document.documentElement.classList.toggle('sidebar-collapsed', state)
  }
}

function toggleCollapse() {
  collapsed.value = !collapsed.value
  writePreference('sidebar_collapsed', collapsed.value ? '1' : '0')
  applyCollapsed(collapsed.value)
}

onMounted(() => {
  applyCollapsed(collapsed.value)
})
</script>
