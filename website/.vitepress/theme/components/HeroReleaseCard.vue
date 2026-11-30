<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useData } from 'vitepress'
import { Download } from 'lucide-vue-next'

const { lang } = useData()
const isFr = computed(() => lang.value.startsWith('fr'))

const version = ref('v0.3.2')
const releaseDate = ref('2026-11-26')

const formattedDate = computed(() => {
  const parts = releaseDate.value.split('-')
  if (parts.length !== 3) return releaseDate.value
  const year = Number(parts[0])
  const monthIdx = Number(parts[1]) - 1
  const day = Number(parts[2])
  const monthsEn = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
  const monthsFr = ['janv.', 'févr.', 'mars', 'avr.', 'mai', 'juin', 'juil.', 'août', 'sept.', 'oct.', 'nov.', 'déc.']
  const month = (isFr.value ? monthsFr : monthsEn)[monthIdx] || ''
  return `${day} ${month} ${year}`
})

onMounted(async () => {
  const controller = new AbortController()
  const timer = setTimeout(() => controller.abort(), 5000)
  try {
    const resp = await fetch('https://api.github.com/repos/loeuf237/animelab/releases/latest', {
      signal: controller.signal,
      headers: { Accept: 'application/vnd.github+json' },
    })
    if (!resp.ok) return
    const data = (await resp.json()) as { tag_name?: string; published_at?: string }
    if (data.tag_name) version.value = data.tag_name
    if (data.published_at) releaseDate.value = data.published_at.slice(0, 10)
  } catch {
    /* Static v0.3.2 fallback */
  } finally {
    clearTimeout(timer)
  }
})
</script>

<template>
  <div class="al-hero-release-wrap">
    <div class="al-hero-release">
      <div class="al-hr-left">
        <span class="al-hr-kicker">
          {{ isFr ? 'Dernière version stable' : 'Latest stable release' }}
        </span>
        <strong class="al-hr-title">AnimeLab {{ version }}</strong>
        <span class="al-hr-date">
          {{ isFr ? 'Publiée le' : 'Released' }} {{ formattedDate }}
        </span>
      </div>
      <a :href="isFr ? '/fr/download' : '/download'" class="al-hr-btn">
        <Download :size="15" aria-hidden="true" />
        {{ isFr ? 'Télécharger' : 'Download' }}
      </a>
    </div>
  </div>
</template>

<style scoped>
.al-hero-release-wrap {
  display: flex;
  justify-content: center;
  margin-top: 22px;
}

@media (min-width: 960px) {
  .al-hero-release-wrap {
    justify-content: flex-start;
  }
}

.al-hero-release {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  width: 100%;
  max-width: 348px;
  padding: 14px 16px;
  border-radius: 12px;
  background: var(--vp-c-bg-soft);
  border: 1px solid var(--vp-c-divider);
}

.al-hr-left {
  display: flex;
  flex-direction: column;
  text-align: left;
  min-width: 0;
}

.al-hr-kicker {
  font-size: 0.72rem;
  font-weight: 500;
  color: var(--vp-c-text-2);
  line-height: 1.3;
}

.al-hr-title {
  font-size: 0.96rem;
  font-weight: 700;
  color: var(--vp-c-text-1);
  line-height: 1.35;
  margin: 1px 0;
}

.al-hr-date {
  font-size: 0.76rem;
  color: var(--vp-c-text-2);
  line-height: 1.3;
}

.al-hr-btn {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  flex-shrink: 0;
  padding: 8px 14px;
  border-radius: 8px;
  font-size: 0.85rem;
  font-weight: 600;
  text-decoration: none;
  background: var(--vp-c-brand-1);
  color: #091416;
  transition: background-color 0.16s ease;
}

:global(html:not(.dark)) .al-hr-btn {
  color: #ffffff;
}

.al-hr-btn:hover {
  background: var(--vp-c-brand-2);
}
</style>
