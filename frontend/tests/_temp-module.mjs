import { mkdtempSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { pathToFileURL } from 'node:url'

let tempDir = ''
let counter = 0

/**
 * Write a transpiled test module to a temporary `.mjs` file and return its `file://` URL.
 * Keeping modules out of nested `data:text/javascript;base64,...` URLs prevents Node stack
 * traces from emitting multi-hundred-kilobyte single lines that stall CI log processors.
 */
export function tempModuleUrl(source, label = 'module') {
  if (!tempDir) {
    tempDir = mkdtempSync(join(tmpdir(), 'animelab-vue-test-'))
    process.once('exit', () => {
      try {
        rmSync(tempDir, { recursive: true, force: true })
      } catch {
        // Ignore cleanup failures during process shutdown.
      }
    })
  }
  const safeLabel = String(label || 'module').replace(/[^a-zA-Z0-9._-]+/g, '-')
  const file = join(tempDir, `${++counter}-${safeLabel}.mjs`)
  writeFileSync(file, source, 'utf8')
  return pathToFileURL(file).href
}
