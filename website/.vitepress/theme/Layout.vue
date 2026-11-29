<script setup lang="ts">
import DefaultTheme from 'vitepress/theme'
import HeroPhoneMockup from './components/HeroPhoneMockup.vue'
import HeroReleaseCard from './components/HeroReleaseCard.vue'

const { Layout } = DefaultTheme
</script>

<template>
  <Layout>
    <template #home-hero-actions-after>
      <HeroReleaseCard />
    </template>
    <template #home-hero-image>
      <HeroPhoneMockup />
    </template>
  </Layout>
</template>
