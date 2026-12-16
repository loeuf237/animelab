import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import VueI18nPlugin from '@intlify/unplugin-vue-i18n/vite'
import { fileURLToPath, URL } from 'node:url'

// https://vite.dev/config/
export default defineConfig({
  plugins: [
    vue(),
    VueI18nPlugin({
      include: [fileURLToPath(new URL('../animelab/locales/**/*.json', import.meta.url))],
      compositionOnly: true,
      fullInstall: false,
    }),
  ],
  // Android 10/11 devices can retain older System WebView builds. Lower modern
  // syntax (including logical assignments) instead of shipping a blank screen.
  build: {
    target: 'chrome80',
  },
  resolve: {
    alias: {
      '@': fileURLToPath(new URL('./src', import.meta.url)),
      '@locales': fileURLToPath(new URL('../animelab/locales', import.meta.url)),
    },
  },
  server: {
    port: 5173,
    host: '127.0.0.1',
    fs: {
      allow: ['..'],
    },
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:8080',
        changeOrigin: true,
      },
      '/static': {
        target: 'http://127.0.0.1:8080',
        changeOrigin: true,
      },
      '/manifest.json': {
        target: 'http://127.0.0.1:8080',
        changeOrigin: true,
      },
      '/sw.js': {
        target: 'http://127.0.0.1:8080',
        changeOrigin: true,
      },
      '/offline.html': {
        target: 'http://127.0.0.1:8080',
        changeOrigin: true,
      },
    },
  },
})
