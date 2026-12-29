import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import VueI18nPlugin from '@intlify/unplugin-vue-i18n/vite'
import { fileURLToPath, URL } from 'node:url'

// https://vite.dev/config/
export default defineConfig({
  plugins: [
    vue(),
    VueI18nPlugin({
      include: [fileURLToPath(new URL('../animelab/locales/*/*.json', import.meta.url))],
      compositionOnly: true,
      fullInstall: false,
    }),
  ],
  // Android 10/11 devices can retain older System WebView builds. Lower modern
  // syntax (including logical assignments) instead of shipping a blank screen.
  build: {
    target: 'chrome80',
    // All eager and route chunks stay <= 125 kB; only the on-demand hls.js ESM
    // bundle (~584 kB minified, lazy-imported exclusively for .m3u8 streams) sits above 500 kB.
    chunkSizeWarningLimit: 600,
    rolldownOptions: {
      output: {
        codeSplitting: {
          groups: [
            {
              name: 'vendor-vue',
              test: /node_modules\/(vue|@vue|vue-router|pinia)\//,
              priority: 30,
            },
            {
              name: 'vendor-i18n',
              test: /node_modules\/(vue-i18n|@intlify)\//,
              priority: 25,
            },
            {
              name: 'vendor-icons',
              test: /node_modules\/lucide-vue-next\//,
              priority: 20,
            },
            {
              name: 'vendor-hls',
              test: /node_modules\/hls\.js\//,
              priority: 20,
            },
            {
              name: 'locales-fr',
              test: /animelab\/locales\/fr\//,
              priority: 15,
            },
            {
              name: 'locales-en',
              test: /animelab\/locales\/en\//,
              priority: 15,
            },
          ],
        },
      },
    },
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
