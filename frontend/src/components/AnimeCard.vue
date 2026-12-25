<template>
  <PosterCard
    :title="anime.title"
    :image-url="anime.imageUrl"
    :to="{ path: '/anime', query: { url: anime.url, source: anime.source || '' } }"
    :subtitle="anime.latestEpisode || anime.type || 'Animé'"
    :version="anime.source"
    :episode-info="anime.rating ? `★ ${Number(anime.rating).toFixed(1)}` : anime.status"
    :anime-url="anime.url"
    :anime-source="anime.source || ''"
  />
</template>

<script setup lang="ts">
import PosterCard from '@/components/PosterCard.vue'
import type { AnimeResult } from '@/types'

defineProps<{
  anime: AnimeResult
}>()
</script>
