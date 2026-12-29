import type { Theme } from 'vitepress'
import DefaultTheme from 'vitepress/theme'
import Layout from './Layout.vue'
import DemoCatalogPage from './components/DemoCatalogPage.vue'
import DownloadCenter from './components/DownloadCenter.vue'
import HomeTrustSection from './components/HomeTrustSection.vue'
import ShowcaseGallery from './components/ShowcaseGallery.vue'
import './custom.css'

export default {
  extends: DefaultTheme,
  Layout,
  enhanceApp({ app }) {
    app.component('DemoCatalogPage', DemoCatalogPage)
    app.component('DownloadCenter', DownloadCenter)
    app.component('HomeTrustSection', HomeTrustSection)
    app.component('ShowcaseGallery', ShowcaseGallery)
  },
} satisfies Theme
