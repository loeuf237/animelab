import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import { test } from 'node:test'
import ts from 'typescript'
import { createRenderer, defineComponent, h, nextTick, ref } from 'vue'
import { tempModuleUrl } from './_temp-module.mjs'

async function loadClickOutsideModule() {
  const source = await readFile(new URL('../src/utils/clickOutside.ts', import.meta.url), 'utf8')
  const code = ts
    .transpileModule(source, {
      compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 },
    })
    .outputText.replace("'vue'", JSON.stringify(import.meta.resolve('vue')))
  return import(tempModuleUrl(code, 'clickOutside'))
}

function createNoopRenderer() {
  const noop = () => {}
  return createRenderer({
    patchProp: noop,
    insert: noop,
    remove: noop,
    createElement: (type) => ({ type }),
    createText: (text) => ({ text }),
    createComment: (text) => ({ comment: text }),
    setText: noop,
    setElementText: noop,
    parentNode: () => null,
    nextSibling: () => null,
  })
}

test('useClickOutside closes on outside pointerdown and Escape, ignores inside clicks, and cleans up listeners', async () => {
  const { useClickOutside, useEscapeKey } = await loadClickOutsideModule()

  const listeners = new Map()
  const originalDocument = globalThis.document
  const fakeDoc = {
    addEventListener(type, fn, capture) {
      const key = `${type}:${Boolean(capture)}`
      if (!listeners.has(key)) listeners.set(key, new Set())
      listeners.get(key).add(fn)
    },
    removeEventListener(type, fn, capture) {
      const key = `${type}:${Boolean(capture)}`
      listeners.get(key)?.delete(fn)
    },
    dispatch(type, event, capture = false) {
      const key = `${type}:${Boolean(capture)}`
      for (const fn of [...(listeners.get(key) || [])]) fn(event)
    },
  }
  globalThis.document = fakeDoc

  try {
    const insideNode = { id: 'inside' }
    const outsideNode = { id: 'outside' }
    const containerEl = {
      contains: (node) => node === insideNode || node === containerEl,
    }

    const isOpen = ref(false)
    const sheetOpen = ref(false)
    let closes = 0
    let sheetCloses = 0
    const containerRef = ref(containerEl)

    const Comp = defineComponent({
      setup() {
        useClickOutside(containerRef, isOpen, () => {
          closes += 1
          isOpen.value = false
        })
        useEscapeKey(sheetOpen, () => {
          sheetCloses += 1
          sheetOpen.value = false
        })
        return () => h('div')
      },
    })

    const renderer = createNoopRenderer()
    const app = renderer.createApp(Comp)
    app.mount({})

    // Closed initially -> zero active listeners
    assert.equal(listeners.get('pointerdown:true')?.size ?? 0, 0)
    assert.equal(listeners.get('keydown:false')?.size ?? 0, 0)

    // Open menu -> capture pointerdown + keydown listeners attach
    isOpen.value = true
    await nextTick()
    assert.equal(listeners.get('pointerdown:true')?.size, 1)
    assert.equal(listeners.get('keydown:false')?.size, 1)

    // Click inside container -> remains open
    fakeDoc.dispatch('pointerdown', { target: insideNode }, true)
    assert.equal(isOpen.value, true)
    assert.equal(closes, 0)

    // Click outside container -> closes and detaches listeners
    fakeDoc.dispatch('pointerdown', { target: outsideNode }, true)
    await nextTick()
    assert.equal(isOpen.value, false)
    assert.equal(closes, 1)
    assert.equal(listeners.get('pointerdown:true')?.size, 0)

    // Reopen and press Escape -> closes
    isOpen.value = true
    await nextTick()
    fakeDoc.dispatch('keydown', { key: 'Escape' }, false)
    await nextTick()
    assert.equal(isOpen.value, false)
    assert.equal(closes, 2)

    // Sheet Escape dismissal
    sheetOpen.value = true
    await nextTick()
    fakeDoc.dispatch('keydown', { key: 'Escape' }, false)
    await nextTick()
    assert.equal(sheetOpen.value, false)
    assert.equal(sheetCloses, 1)

    app.unmount()
    assert.equal(listeners.get('pointerdown:true')?.size ?? 0, 0)
    assert.equal(listeners.get('keydown:false')?.size ?? 0, 0)
  } finally {
    globalThis.document = originalDocument
  }
})

test('local series hide Auto-DL controls and eligible popovers wire useClickOutside', async () => {
  const [librarySrc, detailSrc, favoritesSrc, extensionsSrc, sourcesSrc, navbarSrc, homeSrc] =
    await Promise.all([
      readFile(new URL('../src/views/LibraryView.vue', import.meta.url), 'utf8'),
      readFile(new URL('../src/views/AnimeDetailView.vue', import.meta.url), 'utf8'),
      readFile(new URL('../src/views/FavoritesView.vue', import.meta.url), 'utf8'),
      readFile(new URL('../src/views/ExtensionsView.vue', import.meta.url), 'utf8'),
      readFile(new URL('../src/views/SourcesView.vue', import.meta.url), 'utf8'),
      readFile(new URL('../src/components/Navbar.vue', import.meta.url), 'utf8'),
      readFile(new URL('../src/views/HomeView.vue', import.meta.url), 'utf8'),
    ])

  // Point 1: Auto-DL controls hidden on local series across Library, Detail, and Favorites views
  assert.match(librarySrc, /v-if="fav\.source !== 'local'"[\s\S]{0,160}lib-mini-switch/)
  assert.match(librarySrc, /v-if="fav\.source !== 'local' && fav\.autoDownload"/)
  assert.match(
    detailSrc,
    /<template v-if="detail\.source !== 'local'">[\s\S]{0,400}detail-auto-dl-btn/,
  )
  assert.match(favoritesSrc, /v-if="fav\.source !== 'local'" class="card-options"/)

  // Point 3: Click-outside wired across all eligible popovers/dropdowns
  for (const [name, src] of [
    ['LibraryView', librarySrc],
    ['AnimeDetailView', detailSrc],
    ['ExtensionsView', extensionsSrc],
    ['SourcesView', sourcesSrc],
    ['Navbar', navbarSrc],
  ]) {
    assert.match(src, /useClickOutside\(/, `${name} should wire useClickOutside`)
  }
  assert.match(homeSrc, /useEscapeKey\(/)
})
