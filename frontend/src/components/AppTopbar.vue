<template>
  <header class="app-topbar">
    <!-- Desktop Window Navigation Cluster -->
    <div v-if="platformRuntime === 'desktop'" class="topbar-nav-cluster">
      <button
        type="button"
        class="icon-button"
        :aria-label="$t('ui.back')"
        :title="$t('ui.back')"
        @click="router.back()"
      >
        <ArrowLeft :size="17" aria-hidden="true" />
      </button>
      <button
        type="button"
        class="icon-button"
        :aria-label="$t('ui.next')"
        :title="$t('ui.next')"
        @click="router.forward()"
      >
        <ArrowRight :size="17" aria-hidden="true" />
      </button>
    </div>

    <!-- Mobile Contextual App Bar Leading Area -->
    <div class="topbar-mobile-leading">
      <button
        v-if="isMobileSubPage"
        type="button"
        class="icon-button"
        :aria-label="$t('ui.back_2')"
        :title="$t('ui.back_2')"
        @click="goBack"
      >
        <ArrowLeft :size="19" aria-hidden="true" />
      </button>
      <span class="topbar-mobile-title">{{ mobileTitle }}</span>
    </div>

    <router-link to="/library" class="brand-mark-mobile" aria-label="AnimeLab">
      <img :src="brandIcon" :alt="$t('ui.animelab_logo')" class="brand-logo-img" />
    </router-link>

    <button
      type="button"
      class="top-search search-input-wrap search-trigger"
      :aria-label="$t('ui.open_search')"
      aria-keyshortcuts="Control+K Meta+K"
      @click="emitOpenPalette"
    >
      <Search :size="17" class="search-icon" aria-hidden="true" />
      <span>{{ $t('ui.search') }}</span>
      <kbd class="search-shortcut">{{ searchShortcut }}</kbd>
    </button>

    <div class="top-actions">
      <a
        v-if="sharedUser"
        href="/auth/account"
        class="icon-button"
        :title="$t('ui.my_account')"
        :aria-label="$t('ui.my_account')"
      >
        <User :size="18" aria-hidden="true" />
      </a>

      <!-- Language menu (hidden on mobile; reachable inside MoreView & SettingsView) -->
      <div ref="langMenuRef" class="lang-menu-wrap">
        <button
          class="icon-button lang-toggle-btn"
          type="button"
          :title="`${$t('ui.language_menu')} (${i18nStore.currentMeta.nativeName})`"
          :aria-label="$t('ui.language_menu')"
          aria-haspopup="menu"
          :aria-expanded="langMenuOpen"
          @click="toggleLangMenu"
        >
          <span class="lang-toggle-code">{{ shortCode(i18nStore.currentLang) }}</span>
        </button>

        <div
          v-if="langMenuOpen"
          class="lang-menu-popover"
          role="menu"
          :aria-label="$t('ui.language_menu')"
          @keydown.escape="langMenuOpen = false"
        >
          <button
            v-for="loc in i18nStore.languages"
            :key="loc.code"
            type="button"
            class="lang-menu-item"
            :class="{ active: loc.code === i18nStore.currentLang }"
            role="menuitemradio"
            :aria-checked="loc.code === i18nStore.currentLang"
            @click="selectLang(loc.code)"
          >
            <span class="lang-menu-name">
              <span>{{ loc.nativeName }}</span>
              <small v-if="loc.completion !== undefined && loc.completion < 100">
                {{ loc.completion }}%
              </small>
            </span>
            <Check v-if="loc.code === i18nStore.currentLang" :size="14" aria-hidden="true" />
          </button>

          <a
            :href="i18nStore.contributeUrl"
            target="_blank"
            rel="noopener noreferrer"
            class="lang-menu-footer"
            role="menuitem"
            @click="langMenuOpen = false"
          >
            <Globe :size="13" aria-hidden="true" />
            <span>{{ $t('ui.help_improve_translations') }}</span>
          </a>
        </div>
      </div>

      <!-- Theme toggle -->
      <button
        class="icon-button"
        type="button"
        :title="$t('ui.toggle_theme')"
        :aria-label="$t('ui.toggle_theme')"
        @click="toggleTheme"
      >
        <Moon v-if="theme === 'dark'" :size="18" aria-hidden="true" />
        <Sun v-else :size="18" aria-hidden="true" />
      </button>

      <!-- Settings shortcut (desktop) -->
      <router-link
        to="/settings"
        class="icon-button settings-shortcut-link"
        :title="$t('ui.settings')"
        :aria-label="$t('ui.settings')"
      >
        <Settings :size="18" aria-hidden="true" />
      </router-link>
    </div>
  </header>
</template>

<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  ArrowLeft,
  ArrowRight,
  Check,
  Globe,
  Moon,
  Search,
  Settings,
  Sun,
  User,
} from 'lucide-vue-next'
import brandIcon from '@/assets/brand-icon.png'
import { tx } from '@/utils/locale'
import { useI18n } from 'vue-i18n'
import { formatShortcut, platformRuntime } from '@/utils/platform'
import { effectiveTheme as theme, palette, setAppearance } from '@/stores/appearance'
import { api } from '@/api/client'
import { useI18nStore } from '@/stores/i18n'
import { sharedUser } from '@/stores/sharedSession'

const emit = defineEmits<{
  (e: 'open-palette'): void
}>()

const { t } = useI18n()
const route = useRoute()
const router = useRouter()
const i18nStore = useI18nStore()

const langMenuOpen = ref(false)
const langMenuRef = ref<HTMLElement | null>(null)

const searchShortcut = computed(() => formatShortcut('K'))
const isMobileSubPage = computed(() =>
  Boolean(
    route.meta?.isSubPage ||
    route.params?.sourceId ||
    (route.path === '/settings' && Boolean(route.query?.tab)),
  ),
)
const SETTINGS_TAB_TITLE_KEYS: Record<string, string> = {
  general: 'ui.general',
  downloads: 'ui.downloads',
  storage: 'ui.system_storage',
  proxy: 'ui.proxy_network',
  about: 'ui.about',
}
const mobileTitle = computed(() => {
  if (route.path === '/settings') {
    const tab = String(route.query?.tab || '')
    if (tab === 'sources') return 'Sources'
    const key = SETTINGS_TAB_TITLE_KEYS[tab]
    if (key) return t(key)
  }
  const metaTitle = String(route.meta?.titleKey || 'AnimeLab')
  return tx(metaTitle)
})

function shortCode(code: string): string {
  return code.split('-')[0]?.toUpperCase() || code.toUpperCase()
}

function emitOpenPalette() {
  emit('open-palette')
}

function goBack() {
  if (window.history.length > 1) router.back()
  else if (route.path === '/settings' && route.query?.tab) void router.push('/settings')
  else void router.push('/')
}

function toggleTheme() {
  const newTheme = theme.value === 'dark' ? 'light' : 'dark'
  setAppearance(newTheme, palette.value)
  void api.saveAppPreferences({ theme: newTheme, palette: palette.value }).catch(() => {})
}

function toggleLangMenu() {
  langMenuOpen.value = !langMenuOpen.value
}

async function selectLang(code: string) {
  langMenuOpen.value = false
  await i18nStore.changeLanguage(code)
}

function onDocumentClick(event: MouseEvent) {
  if (!langMenuOpen.value || !langMenuRef.value) return
  if (event.target instanceof Node && !langMenuRef.value.contains(event.target)) {
    langMenuOpen.value = false
  }
}

onMounted(() => {
  document.addEventListener('click', onDocumentClick)
})

onUnmounted(() => {
  document.removeEventListener('click', onDocumentClick)
})
</script>
