import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import { test } from 'node:test'
import ts from 'typescript'

const mediaSource = await readFile(new URL('../src/utils/media.ts', import.meta.url), 'utf8')
const transpiled = ts.transpileModule(mediaSource, {
  compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 },
}).outputText
const mediaMod = await import(
  `data:text/javascript;base64,${Buffer.from(transpiled).toString('base64')}`
)

const {
  registerProxiedHosts,
  clearProxiedHosts,
  isRemoteHttpUrl,
  proxyImageUrl,
  needsImageProxy,
  resolveImageUrl,
  canFallbackToImageProxy,
} = mediaMod

test('resolveImageUrl dynamically proxies hosts registered by active source plugins', (t) => {
  t.after(() => clearProxiedHosts())
  clearProxiedHosts()

  const pluginImg = 'https://cdn.example-source.test/posters/460x630.jpg'
  assert.equal(needsImageProxy(pluginImg), false)
  assert.equal(resolveImageUrl(pluginImg), pluginImg)

  registerProxiedHosts(['https://example-source.test', 'cdn.example-source.test'])
  assert.equal(needsImageProxy(pluginImg), true)
  assert.equal(
    resolveImageUrl(pluginImg),
    `/api/media/image-proxy?url=${encodeURIComponent(pluginImg)}`,
  )

  const subHost = 'https://media.example-source.test/cover.jpg'
  assert.equal(needsImageProxy(subHost), true)
  assert.equal(
    resolveImageUrl(subHost),
    `/api/media/image-proxy?url=${encodeURIComponent(subHost)}`,
  )
})

test('resolveImageUrl leaves TMDB, local, data, empty and already-proxied URLs intact', () => {
  const tmdb = 'https://image.tmdb.org/t/p/w500/poster.jpg'
  assert.equal(needsImageProxy(tmdb), false)
  assert.equal(resolveImageUrl(tmdb), tmdb)
  assert.equal(resolveImageUrl('/static/placeholder.jpg'), '/static/placeholder.jpg')
  assert.equal(resolveImageUrl('data:image/png;base64,AAA'), 'data:image/png;base64,AAA')
  assert.equal(resolveImageUrl(''), '')
  assert.equal(resolveImageUrl(null), '')

  const proxied = proxyImageUrl('https://cdn.example-source.test/cover.jpg')
  assert.equal(proxyImageUrl(proxied), proxied)
  assert.equal(resolveImageUrl(proxied), proxied)
})

test('canFallbackToImageProxy only permits one proxy retry for non-proxied http(s) URLs', () => {
  const extUrl = 'https://cdn.example.invalid/poster.jpg'
  assert.equal(isRemoteHttpUrl(extUrl), true)
  assert.equal(canFallbackToImageProxy(extUrl, extUrl), true)
  assert.equal(canFallbackToImageProxy(extUrl, proxyImageUrl(extUrl)), false)
  assert.equal(canFallbackToImageProxy('/static/placeholder.jpg', '/static/placeholder.jpg'), false)
  assert.equal(canFallbackToImageProxy('', ''), false)
})
