import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import test from 'node:test'
import ts from 'typescript'
import { createPinia, setActivePinia } from 'pinia'
import { tempModuleUrl } from './_temp-module.mjs'

function inline(source, label = 'verif-stub') {
  return tempModuleUrl(source, label)
}

async function moduleUrl(path, replacements = {}) {
  const source = await readFile(new URL(path, import.meta.url), 'utf8')
  let code = ts.transpileModule(source, {
    compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 },
  }).outputText
  for (const [name, url] of Object.entries(replacements)) {
    code = code.replaceAll(`'${name}'`, JSON.stringify(url))
    code = code.replaceAll(`"${name}"`, JSON.stringify(url))
  }
  return tempModuleUrl(code, path.split('/').pop() || 'mod')
}

async function loadVerificationStore({ platform = 'android' } = {}) {
  setActivePinia(createPinia())
  const requests = []
  const sessionsPayload =
    platform === 'android'
      ? {
          browsers: [],
          webviewAvailable: true,
          platform: 'android',
          clientLocal: true,
          preferredMode: 'webview',
          modes: [
            { id: 'manual', available: true, capturesCookies: false, reason: null },
            {
              id: 'browser',
              available: false,
              capturesCookies: true,
              reason: 'android_no_desktop_browser',
            },
            { id: 'webview', available: true, capturesCookies: true, reason: null },
          ],
          sessions: [],
        }
      : {
          browsers: [{ name: 'chromium' }],
          webviewAvailable: true,
          platform: 'desktop',
          clientLocal: true,
          preferredMode: 'webview',
          modes: [
            { id: 'manual', available: true, capturesCookies: false, reason: null },
            { id: 'browser', available: true, capturesCookies: true, reason: null },
            { id: 'webview', available: true, capturesCookies: true, reason: null },
          ],
          sessions: [],
        }

  const clientApiStub = inline(`
    export class ApiError extends Error {
      constructor(message, status = 500, data = {}) {
        super(message);
        this.status = status;
        this.data = data;
      }
    }
    export const api = {
      async getNetworkSessions() {
        globalThis.__verifReqs.push({ type: 'sessions' });
        return globalThis.__verifSessionsPayload;
      },
      async startNetworkVerification(domain, browser, mode) {
        globalThis.__verifReqs.push({ type: 'start', domain, browser, mode });
        return { job: { id: 'job-1', domain, status: 'pending', url: 'https://' + domain + '/', mode: mode || 'webview' } };
      },
      async openWebView(url, browser, mode) {
        globalThis.__verifReqs.push({ type: 'open', url, browser, mode });
        return { job: { id: 'job-open', domain: new URL(url).hostname, status: 'pending', url, mode: mode || 'webview' } };
      },
      async getNetworkVerification(id) {
        return { job: { id, domain: 'example.test', status: 'pending', mode: 'webview' } };
      },
      async completeNetworkVerification(id) {
        return { success: true, job: { id, domain: 'example.test', status: 'completed', mode: 'webview' } };
      },
      async cancelNetworkVerification() { return { cancelled: true }; },
      async recheckNetworkSource(domain) { return { domain, resumed: 1 }; },
    };
  `)

  const platformStub = inline(`
    export const platformRuntime = { get value() { return globalThis.__verifPlatform; } };
  `)
  const browserUrl = await moduleUrl('../src/utils/browser.ts')

  globalThis.__verifReqs = requests
  globalThis.__verifPlatform = platform
  globalThis.__verifSessionsPayload = sessionsPayload

  const { useVerificationStore } = await import(
    await moduleUrl('../src/stores/verification.ts', {
      '@/api/client': clientApiStub,
      '@/utils/browser': browserUrl,
      '@/utils/platform': platformStub,
      vue: import.meta.resolve('vue'),
      pinia: import.meta.resolve('pinia'),
    })
  )
  return { useVerificationStore, requests }
}

test('android verification store defaults to in-app webview even before options resolve', async () => {
  const { useVerificationStore, requests } = await loadVerificationStore({ platform: 'android' })
  const store = useVerificationStore()

  assert.equal(store.isLoaded, false)
  assert.equal(store.canOpenWebView, true)
  assert.equal(store.preferredMode('animepahe.pw'), 'webview')
  const modeMap = Object.fromEntries(store.modes('animepahe.pw').map((m) => [m.id, m.available]))
  assert.equal(modeMap.webview, true)
  assert.equal(modeMap.browser, false)

  await store.start('animepahe.pw', 'auto')
  try {
    assert.equal(requests[0].type, 'sessions')
    assert.equal(requests[1].type, 'start')
    assert.equal(requests[1].mode, 'webview')
  } finally {
    await store.cancel()
  }
})

test('openWebView refreshes options if unloaded and routes through verification/open', async () => {
  const { useVerificationStore, requests } = await loadVerificationStore({ platform: 'android' })
  const store = useVerificationStore()
  await store.openWebView('https://fs016.lol/anime')
  try {
    assert.equal(requests[0].type, 'sessions')
    assert.equal(requests[1].type, 'open')
    assert.equal(requests[1].url, 'https://fs016.lol/anime')
  } finally {
    await store.cancel()
  }
})

test('HomeView and VerificationPrompt never expose top-level external browser links while managed verification is available or loading', async () => {
  const home = await readFile(new URL('../src/views/HomeView.vue', import.meta.url), 'utf8')
  const prompt = await readFile(
    new URL('../src/components/VerificationPrompt.vue', import.meta.url),
    'utf8',
  )
  assert.match(
    home,
    /v-else-if="verification\.preferredMode\(challenge\.domain\) \|\| verification\.isRefreshing"/,
  )
  assert.match(home, /verification\.canOpenWebView \|\| verification\.isRefreshing/)
  assert.match(
    prompt,
    /v-if="!verification\.preferredMode\(challenge\.domain\) && !verification\.isRefreshing"/,
  )
})
