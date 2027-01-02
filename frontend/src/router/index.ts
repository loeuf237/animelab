import { createRouter, createWebHistory } from 'vue-router'
import { getRouterBase } from './base'
import { useSearchContext } from '@/stores/searchContext'
import LibraryView from '@/views/LibraryView.vue'

export const preloadHomeView = () => import('@/views/HomeView.vue')

const routes = [
  {
    path: '/',
    redirect: (to: { query: Record<string, unknown> }) => ({
      path: '/library',
      query: to.query as Record<string, string | string[]>,
    }),
  },
  {
    path: '/library',
    name: 'library',
    component: LibraryView,
    meta: { titleKey: 'Bibliothèque', rootTab: 'library', isSubPage: false },
  },
  {
    path: '/home',
    name: 'home',
    component: preloadHomeView,
    meta: { titleKey: 'Flux', rootTab: 'home', isSubPage: false },
  },
  {
    path: '/sources/:sourceId?',
    name: 'sources',
    component: () => import('@/views/SourcesView.vue'),
    meta: { titleKey: 'Explorer', rootTab: 'explore', isSubPage: false },
  },
  {
    path: '/anime',
    name: 'anime-detail',
    component: () => import('@/views/AnimeDetailView.vue'),
    meta: { titleKey: 'Fiche animé', isSubPage: true },
  },
  {
    path: '/downloads',
    name: 'downloads',
    component: () => import('@/views/DownloadsView.vue'),
    meta: { titleKey: 'Téléchargements', rootTab: 'downloads', isSubPage: false },
  },
  {
    path: '/favorites',
    redirect: '/library',
  },
  {
    path: '/more',
    name: 'more',
    component: () => import('@/views/MoreView.vue'),
    meta: { titleKey: 'Plus', rootTab: 'more', isSubPage: false },
  },
  {
    path: '/history',
    name: 'history',
    component: () => import('@/views/HistoryView.vue'),
    meta: { titleKey: 'Historique', rootTab: 'more', isSubPage: true },
  },
  {
    path: '/extensions',
    name: 'extensions',
    component: () => import('@/views/ExtensionsView.vue'),
    meta: { titleKey: 'Explorer', rootTab: 'explore', isSubPage: false },
  },
  {
    path: '/settings',
    name: 'settings',
    component: () => import('@/views/SettingsView.vue'),
    meta: { titleKey: 'Paramètres', rootTab: 'more', isSubPage: true },
  },
  {
    path: '/pip-player',
    name: 'pip-player',
    component: () => import('@/views/DesktopPipPlayerView.vue'),
    meta: { titleKey: 'Image dans l’image', isStandalonePip: true },
  },
  {
    path: '/:pathMatch(.*)*',
    redirect: '/library',
  },
]

const positions = new Map<string, { left: number; top: number }>()
const router = createRouter({
  history: createWebHistory(getRouterBase(window.location.pathname)),
  routes,
  scrollBehavior(to, _from, savedPosition) {
    return savedPosition || positions.get(to.fullPath) || { top: 0 }
  },
})

router.beforeEach((_to, from) => {
  positions.set(from.fullPath, { left: window.scrollX, top: window.scrollY })
  if (positions.size > 50) positions.delete(positions.keys().next().value!)
})

router.afterEach((to, from, failure) => {
  if (!failure && from.name === 'anime-detail' && to.name !== 'anime-detail') {
    useSearchContext().detailUrl = ''
  }
})

export default router
