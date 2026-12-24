<template>
  <div class="more-container fade-in">
    <header class="page-header more-header">
      <div>
        <h1 class="page-title">{{ $t('ui.more') }}</h1>
        <p class="page-sub">
          {{ $t('ui.app_tools_appearance_extensions_and_settings') }}
        </p>
      </div>
    </header>

    <section class="more-identity-card">
      <img :src="brandIcon" :alt="$t('ui.animelab_logo')" class="more-app-icon" />
      <div class="more-app-meta">
        <strong>AnimeLab</strong>
        <span v-if="startup.snapshot?.currentVersion">
          {{ $t('ui.version') }} {{ startup.snapshot.currentVersion }}
        </span>
      </div>
      <a v-if="sharedUser" href="/auth/account" class="btn btn-sm" :title="$t('ui.my_account')">
        <User :size="15" aria-hidden="true" />
        <span>{{ $t('ui.my_account') }}</span>
      </a>
    </section>

    <div class="more-divider" aria-hidden="true"></div>

    <section class="more-quick-card" :aria-label="$t('ui.appearance_language')">
      <h2 class="more-section-label">{{ $t('ui.appearance_language') }}</h2>

      <div class="more-quick-row">
        <span class="more-quick-label">{{ $t('ui.display_mode') }}</span>
        <div class="more-segmented" role="group" :aria-label="$t('ui.display_mode')">
          <button
            v-for="mode in modes"
            :key="mode.id"
            type="button"
            class="more-seg-btn"
            :aria-pressed="themeMode === mode.id"
            @click="chooseTheme(mode.id)"
          >
            {{ $t(mode.labelKey) }}
          </button>
        </div>
      </div>

      <div class="more-quick-row more-lang-desktop">
        <label class="more-quick-label" for="more-lang-select">{{ $t('ui.language') }}</label>
        <select
          id="more-lang-select"
          :value="i18nStore.currentLang"
          class="input-premium more-lang-select"
          :aria-label="$t('ui.language')"
          @change="i18nStore.changeLanguage(($event.target as HTMLSelectElement).value)"
        >
          <option v-for="loc in i18nStore.languages" :key="loc.code" :value="loc.code">
            {{ loc.nativeName }}
          </option>
        </select>
      </div>

      <button
        type="button"
        class="more-list-row more-lang-mobile"
        :aria-label="$t('ui.language')"
        @click="langSheetOpen = true"
      >
        <span class="more-row-icon"><Globe :size="20" aria-hidden="true" /></span>
        <span class="more-row-text">
          <strong>{{ $t('ui.language') }}</strong>
          <small>{{ i18nStore.currentMeta.nativeName }}</small>
        </span>
        <ChevronRight :size="18" class="more-chevron" aria-hidden="true" />
      </button>
    </section>

    <div class="more-divider" aria-hidden="true"></div>

    <nav class="more-list-card" :aria-label="$t('ui.more_shortcuts')">
      <h2 class="more-section-label">{{ $t('ui.tools_and_configuration') }}</h2>

      <router-link to="/history" class="more-list-row">
        <span class="more-row-icon"><History :size="20" aria-hidden="true" /></span>
        <span class="more-row-text">
          <strong>{{ $t('ui.history') }}</strong>
          <small>{{ $t('ui.watched_episodes_and_past_downloads') }}</small>
        </span>
        <ChevronRight :size="18" class="more-chevron" aria-hidden="true" />
      </router-link>

      <router-link to="/extensions" class="more-list-row">
        <span class="more-row-icon"><Puzzle :size="20" aria-hidden="true" /></span>
        <span class="more-row-text">
          <strong>{{ $t('ui.extensions') }}</strong>
          <small>{{ $t('ui.aniyomi_repositories_apk_packages_and_third_part') }}</small>
        </span>
        <ChevronRight :size="18" class="more-chevron" aria-hidden="true" />
      </router-link>

      <router-link to="/settings" class="more-list-row">
        <span class="more-row-icon"><Settings :size="20" aria-hidden="true" /></span>
        <span class="more-row-text">
          <strong>{{ $t('ui.settings') }}</strong>
          <small>{{ $t('ui.storage_downloads_sources_proxy_and_updates') }}</small>
        </span>
        <ChevronRight :size="18" class="more-chevron" aria-hidden="true" />
      </router-link>

      <button type="button" class="more-list-row" @click="startup.screen = 'theme'">
        <span class="more-row-icon"><Palette :size="20" aria-hidden="true" /></span>
        <span class="more-row-text">
          <strong>{{ $t('ui.themes_startup_assistant') }}</strong>
          <small>{{ $t('ui.choose_a_color_palette_or_revisit_initial_setup') }}</small>
        </span>
        <ChevronRight :size="18" class="more-chevron" aria-hidden="true" />
      </button>

      <router-link to="/settings?tab=about" class="more-list-row">
        <span class="more-row-icon"><Info :size="20" aria-hidden="true" /></span>
        <span class="more-row-text">
          <strong>{{ $t('ui.about_animelab') }}</strong>
          <small>{{ $t('ui.version') }} {{ startup.snapshot?.currentVersion || '1.0.0' }}</small>
        </span>
        <ChevronRight :size="18" class="more-chevron" aria-hidden="true" />
      </router-link>

      <a
        href="https://getanimelab.pages.dev"
        target="_blank"
        rel="noopener noreferrer"
        class="more-list-row"
        data-testid="more-help-link"
      >
        <span class="more-row-icon"><HelpCircle :size="20" aria-hidden="true" /></span>
        <span class="more-row-text">
          <strong>{{ $t('ui.help') }}</strong>
          <small>{{ $t('ui.help_website_desc') }}</small>
        </span>
        <ExternalLink :size="16" class="more-chevron" aria-hidden="true" />
      </a>
    </nav>

    <div class="more-support-wrap">
      <a
        href="https://paypal.me/viny237"
        target="_blank"
        rel="noopener noreferrer"
        class="more-support-btn"
        data-testid="more-support-btn"
      >
        <Heart :size="18" class="more-support-heart" aria-hidden="true" />
        <span>{{ $t('ui.support_animelab') }}</span>
      </a>
    </div>

    <MobileOptionSheet
      v-model:open="langSheetOpen"
      :title="$t('ui.language')"
      :model-value="i18nStore.currentLang"
      :options="languageOptions"
      :footer-link="{
        label: $t('ui.contribute_translations'),
        href: i18nStore.contributeUrl,
      }"
      @select="(code) => i18nStore.changeLanguage(code)"
    />
  </div>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import {
  ChevronRight,
  ExternalLink,
  Globe,
  Heart,
  HelpCircle,
  History,
  Info,
  Palette,
  Puzzle,
  Settings,
  User,
} from 'lucide-vue-next'
import brandIcon from '@/assets/brand-icon.png'
import { api } from '@/api/client'
import MobileOptionSheet from '@/components/MobileOptionSheet.vue'
import { palette, setAppearance, themeMode } from '@/stores/appearance'
import { useI18nStore } from '@/stores/i18n'
import { sharedUser } from '@/stores/sharedSession'
import { useStartupStore } from '@/stores/startup'
import type { ThemeMode } from '@/types/startup'
import { useI18n } from 'vue-i18n'

defineOptions({ name: 'MoreView' })

const { t } = useI18n()
const startup = useStartupStore()
const i18nStore = useI18nStore()
const langSheetOpen = ref(false)

const modes: { id: ThemeMode; labelKey: string }[] = [
  { id: 'system', labelKey: 'ui.theme_system' },
  { id: 'light', labelKey: 'ui.theme_light' },
  { id: 'dark', labelKey: 'ui.theme_dark' },
]

const languageOptions = computed(() =>
  i18nStore.languages.map((loc) => ({
    value: loc.code,
    label: loc.nativeName,
    description:
      loc.completion !== undefined && loc.completion < 100
        ? t('ui.translation_coverage', { p0: loc.completion })
        : undefined,
  })),
)

function chooseTheme(mode: ThemeMode) {
  setAppearance(mode, palette.value)
  void api.saveAppPreferences({ theme: mode, palette: palette.value }).catch(() => {})
}
</script>

<style scoped>
.more-container {
  max-width: 760px;
  margin: 0 auto;
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.more-header {
  margin-bottom: 4px;
}

.more-divider {
  display: none;
}

.more-section-label {
  display: none;
  margin: 0;
  padding: 12px 16px 4px;
  font-size: 12px;
  font-weight: 700;
  letter-spacing: 0.04em;
  text-transform: uppercase;
  color: var(--accent);
}

.more-identity-card,
.more-quick-card,
.more-list-card {
  background: var(--panel);
  border: 1px solid var(--line);
  border-radius: var(--radius-lg);
  overflow: hidden;
}

.more-identity-card {
  display: flex;
  align-items: center;
  gap: 14px;
  padding: 16px;
}

.more-app-icon {
  width: 48px;
  height: 48px;
  border-radius: 12px;
  object-fit: cover;
  flex-shrink: 0;
}

.more-app-meta {
  display: flex;
  flex-direction: column;
  gap: 2px;
  flex: 1;
  min-width: 0;
}

.more-app-meta strong {
  font-size: 16px;
  font-weight: 700;
  color: var(--text);
}

.more-app-meta span {
  font-size: 12.5px;
  color: var(--muted);
}

.more-quick-card {
  display: flex;
  flex-direction: column;
}

.more-quick-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
  padding: 14px 16px;
  border-bottom: 1px solid var(--line);
}

.more-quick-row:last-of-type {
  border-bottom: none;
}

.more-lang-mobile {
  display: none;
}

.more-quick-label {
  font-size: 14px;
  font-weight: 600;
  color: var(--text);
}

.more-segmented {
  display: inline-flex;
  border: 1px solid var(--line-strong);
  border-radius: var(--radius-pill);
  overflow: hidden;
}

.more-seg-btn {
  min-height: 36px;
  padding: 0 14px;
  border: 0;
  border-right: 1px solid var(--line-strong);
  background: transparent;
  color: var(--muted);
  font-size: 13px;
  font-weight: 600;
}

.more-seg-btn:last-child {
  border-right: 0;
}

.more-seg-btn[aria-pressed='true'] {
  background: var(--accent-container);
  color: var(--on-accent-container);
}

.more-list-card {
  display: flex;
  flex-direction: column;
}

.more-list-row {
  display: flex;
  align-items: center;
  gap: 14px;
  padding: 14px 16px;
  min-height: 60px;
  border: 0;
  border-bottom: 1px solid var(--line);
  background: transparent;
  color: var(--text);
  text-align: left;
  text-decoration: none;
  width: 100%;
  transition: background var(--transition);
}

.more-list-row:last-child {
  border-bottom: none;
}

.more-list-row:hover {
  background: var(--panel-subtle);
}

.more-row-icon {
  width: 36px;
  height: 36px;
  border-radius: 10px;
  background: var(--accent-container);
  color: var(--on-accent-container);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}

.more-row-text {
  display: flex;
  flex-direction: column;
  gap: 2px;
  flex: 1;
  min-width: 0;
}

.more-row-text strong {
  font-size: 14.5px;
  font-weight: 600;
}

.more-row-text small {
  font-size: 12.5px;
  color: var(--muted);
  line-height: 1.35;
}

.more-chevron {
  color: var(--faint);
  flex-shrink: 0;
}

.more-support-wrap {
  display: flex;
  justify-content: center;
  padding: 12px 16px 8px;
}

.more-support-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 10px;
  min-height: 44px;
  padding: 0 22px;
  border-radius: 12px;
  border: 1.5px solid var(--line-strong);
  background: transparent;
  color: var(--text);
  font-size: 14.5px;
  font-weight: 600;
  text-decoration: none;
  -webkit-tap-highlight-color: transparent;
  transition:
    background var(--transition),
    border-color var(--transition),
    transform var(--transition);
}

@media (hover: hover) {
  .more-support-btn:hover {
    background: var(--panel-subtle);
    border-color: var(--accent);
  }
}

.more-support-btn:active {
  background: var(--panel-subtle);
}

.more-support-heart {
  color: var(--accent);
  fill: currentColor;
  flex-shrink: 0;
}

@media (max-width: 768px) {
  .more-container {
    gap: 0;
    margin: -6px -12px 0;
  }

  .more-header {
    display: none;
  }

  .more-divider {
    display: block;
    height: 1px;
    background: var(--line);
    margin: 4px 16px;
  }

  .more-section-label {
    display: block;
  }

  .more-identity-card,
  .more-quick-card,
  .more-list-card {
    background: transparent;
    border: 0;
    border-radius: 0;
  }

  .more-identity-card {
    padding: 12px 16px 14px;
  }

  .more-quick-row {
    border-bottom: 0;
    padding: 10px 16px;
  }

  .more-lang-desktop {
    display: none;
  }

  .more-lang-mobile {
    display: flex;
  }

  .more-list-row {
    border-bottom: 0;
    min-height: 58px;
    padding: 12px 16px;
  }

  .more-row-icon {
    width: 24px;
    height: 24px;
    border-radius: 0;
    background: transparent;
    color: var(--muted);
  }
}
</style>
