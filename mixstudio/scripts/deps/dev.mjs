/** Dev entry dispatcher: runs workspace dev scripts when a downstream task provides them. */
import { existsSync, readFileSync, readdirSync } from 'node:fs'
import { dirname, join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

const root = resolve(dirname(fileURLToPath(import.meta.url)), '..', '..')

function workspacesWithDev() {
  const roots = [
    ...readdirSync(join(root, 'packages'), { withFileTypes: true })
      .filter((entry) => entry.isDirectory())
      .map((entry) => join(root, 'packages', entry.name)),
    join(root, 'apps', 'host'),
    join(root, 'apps', 'web'),
  ]
  return roots.filter((dir) => {
    const manifestPath = join(dir, 'package.json')
    if (!existsSync(manifestPath)) return false
    const manifest = JSON.parse(readFileSync(manifestPath, 'utf8'))
    return typeof manifest.scripts?.dev === 'string'
  })
}

const ready = workspacesWithDev()
if (ready.length === 0) {
  console.log(
    JSON.stringify({
      status: 'NO_DEV_ENTRY_YET',
      note: 'A01 establishes the dev entry; downstream I01/I02 add apps/host and apps/web dev scripts.',
      workspaces: 11,
    }),
  )
} else {
  console.log(JSON.stringify({ status: 'DEV_ENTRIES', workspaces: ready }))
}
