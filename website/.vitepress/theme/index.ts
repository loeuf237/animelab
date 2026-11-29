import type { Theme } from 'vitepress'
import DefaultTheme from 'vitepress/theme'
import Layout from './Layout.vue'
import DownloadCenter from './components/DownloadCenter.vue'
import ShowcaseGallery from './components/ShowcaseGallery.vue'
import './custom.css'

export default {
  extends: DefaultTheme,
  Layout,
  enhanceApp({ app }) {
    app.component('DownloadCenter', DownloadCenter)
    app.component('ShowcaseGallery', ShowcaseGallery)
  },
} satisfies Theme
