import assert from 'node:assert/strict'
import { existsSync, mkdirSync, readdirSync, rmSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
import test from 'node:test'
import { openHostDb } from '../../apps/host/db/index.ts'
import {
  computePlanDigest,
  type Ref,
} from '../../packages/ports/src/index.ts'
import {
  createProject,
  createWorkspace,
  editClipCmd,
  expectHostError,
  ingestText,
  makePlan,
  planCmd,
  revisePlanCmd,
  sha256Hex,
} from './helpers.ts'

function listFilesRecursive(dir: string): string[] {
  if (!existsSync(dir)) return []
  const files: string[] = []
  for (const entry of readdirSync(dir, { withFileTypes: true })) {
    const next = join(dir, entry.name)
    if (entry.isDirectory()) files.push(...listFilesRecursive(next))
    else files.push(next)
  }
  return files
}

const bytesOf = (text: string): Uint8Array => new TextEncoder().encode(text)

test('content-addressed ingest writes atomically, dedupes and supports ranges', () => {
  const workspace = createWorkspace()
  try {
    const store = workspace.open()
    createProject(store, 'proj-a')
    const first = store.ingestMedia('proj-a', {
      bytes: bytesOf('hello-media'),
      contentType: 'audio/wav',
    })
    const digest = sha256Hex('hello-media')
    assert.equal(first.ref.digest, digest)
    assert.equal(first.byteLength, 11)
    assert.equal(first.contentType, 'audio/wav')
    assert.equal(first.deduped, false)
    const objectPath = join(workspace.mediaRoot, 'proj-a', 'objects', digest.slice(0, 2), digest)
    assert.ok(existsSync(objectPath))
    assert.deepEqual(listFilesRecursive(join(workspace.mediaRoot, 'proj-a', 'tmp')), [])

    const read = store.readMedia('proj-a', first.ref)
    assert.equal(new TextDecoder().decode(read.bytes), 'hello-media')
    assert.equal(read.byteLength, 11)
    assert.equal(read.contentType, 'audio/wav')
    const ranged = store.readMediaRange('proj-a', first.ref, { start: 1, end: 6 })
    assert.equal(new TextDecoder().decode(ranged.bytes), 'ello-')
    assert.deepEqual(ranged.range, { start: 1, end: 6 })

    const sameContentNewVersion = store.ingestMedia('proj-a', {
      bytes: bytesOf('hello-media'),
      contentType: 'audio/wav',
      versionId: 'ver-second',
    })
    assert.equal(sameContentNewVersion.deduped, true)
    assert.equal(sameContentNewVersion.ref.digest, digest)
    assert.equal(sameContentNewVersion.ref.versionId, 'ver-second')
    assert.equal(store.listVersions('proj-a').length, 2)
    const blobs = listFilesRecursive(join(workspace.mediaRoot, 'proj-a', 'objects'))
    assert.equal(blobs.length, 1)

    const repeat = store.ingestMedia('proj-a', {
      bytes: bytesOf('hello-media'),
      contentType: 'audio/wav',
      resourceId: first.ref.resourceId,
      versionId: first.ref.versionId,
    })
    assert.equal(repeat.deduped, true)
    assert.equal(store.listVersions('proj-a').length, 2)
    assert.equal(store.verifyMediaIntegrity('proj-a').ok, true)
    store.close()
  } finally {
    workspace.cleanup()
  }
})

test('disk-full fault during ingest leaves no dangling reference and no stray blob', () => {
  const workspace = createWorkspace()
  try {
    const store = workspace.open()
    createProject(store, 'proj-a')
    expectHostError(
      () =>
        store.ingestMedia(
          'proj-a',
          { bytes: bytesOf('partial-write-media'), contentType: 'audio/wav' },
          { faults: { failWriteAfterBytes: 4 } },
        ),
      'STORAGE_FULL',
    )
    assert.equal(store.listVersions('proj-a').length, 0)
    assert.equal(store.listResources('proj-a').length, 0)
    assert.deepEqual(listFilesRecursive(join(workspace.mediaRoot, 'proj-a', 'objects')), [])
    assert.deepEqual(listFilesRecursive(join(workspace.mediaRoot, 'proj-a', 'tmp')), [])
    assert.equal(store.verifyMediaIntegrity('proj-a').ok, true)

    expectHostError(
      () =>
        store.ingestMedia(
          'proj-a',
          { bytes: bytesOf('db-failure-media'), contentType: 'audio/wav' },
          { faults: { failBeforeDbCommit: true } },
        ),
      'STORAGE_FULL',
    )
    assert.equal(store.listVersions('proj-a').length, 0)
    assert.equal(store.listResources('proj-a').length, 0)
    assert.deepEqual(listFilesRecursive(join(workspace.mediaRoot, 'proj-a', 'objects')), [])
    assert.deepEqual(listFilesRecursive(join(workspace.mediaRoot, 'proj-a', 'tmp')), [])
    const integrity = store.verifyMediaIntegrity('proj-a')
    assert.equal(integrity.ok, true)
    assert.deepEqual(integrity.danglingRefs, [])
    assert.deepEqual(integrity.missingBlobs, [])
    expectHostError(
      () => store.readMedia('proj-a', sha256Hex('partial-write-media')),
      'MEDIA_NOT_FOUND',
    )
    store.close()
  } finally {
    workspace.cleanup()
  }
})

test('resource versions stay immutable when the same version id is reused with different bytes', () => {
  const workspace = createWorkspace()
  try {
    const store = workspace.open()
    createProject(store, 'proj-a')
    const original = ingestText(store, 'proj-a', 'first-bytes', {
      resourceId: 'res-fixed',
      versionId: 'ver-fixed',
    })
    expectHostError(
      () =>
        store.ingestMedia('proj-a', {
          bytes: bytesOf('different-bytes'),
          contentType: 'audio/wav',
          resourceId: 'res-fixed',
          versionId: 'ver-fixed',
        }),
      'IDEMPOTENCY_CONFLICT',
    )
    const versions = store.listVersions('proj-a')
    assert.equal(versions.length, 1)
    assert.equal(versions[0]?.digest, original.digest)
    assert.equal(new TextDecoder().decode(store.readMedia('proj-a', original).bytes), 'first-bytes')
    const blobs = listFilesRecursive(join(workspace.mediaRoot, 'proj-a', 'objects'))
    assert.equal(blobs.length, 1)
    assert.equal(store.verifyMediaIntegrity('proj-a').ok, true)
    store.close()
  } finally {
    workspace.cleanup()
  }
})

test('history-referenced files survive reference removal while orphan blobs are reclaimed', () => {
  const workspace = createWorkspace()
  try {
    const store = workspace.open()
    createProject(store, 'proj-a')
    const ref = ingestText(store, 'proj-a', 'historical-media')
    const plan1 = makePlan({ clipRefs: [ref] })
    store.submitCommand('proj-a', planCmd('proj-a', 0, plan1, 'cmd-plan-1'))
    assert.deepEqual(store.getClip('proj-a', 'clip-1')?.references, [ref])

    const plan2 = makePlan({ planRev: 2, clipRefs: [] })
    store.submitCommand(
      'proj-a',
      revisePlanCmd('proj-a', 1, plan2, computePlanDigest(plan1), 'drop reference', 'cmd-revise'),
    )
    assert.equal(store.getProject('proj-a').rev, 2)
    // deletion first removes the current reference
    assert.deepEqual(store.getClip('proj-a', 'clip-1')?.references, [])

    const orphanDigest = sha256Hex('orphan-blob-not-in-db')
    const orphanPath = join(
      workspace.mediaRoot,
      'proj-a',
      'objects',
      orphanDigest.slice(0, 2),
      orphanDigest,
    )
    mkdirSync(join(workspace.mediaRoot, 'proj-a', 'objects', orphanDigest.slice(0, 2)), {
      recursive: true,
    })
    writeFileSync(orphanPath, 'orphan')

    const gc = store.gcMedia({ projectId: 'proj-a', deleteOrphans: true })
    assert.ok(gc.protected.includes(ref.digest), 'history-referenced digest must be protected')
    assert.ok(gc.orphans.includes(orphanDigest))
    assert.ok(gc.deleted.includes(orphanDigest))
    assert.equal(existsSync(orphanPath), false)
    const blobPath = join(workspace.mediaRoot, 'proj-a', 'objects', ref.digest.slice(0, 2), ref.digest)
    assert.ok(existsSync(blobPath))
    assert.equal(new TextDecoder().decode(store.readMedia('proj-a', ref).bytes), 'historical-media')
    assert.equal(store.verifyMediaIntegrity('proj-a').ok, true)
    store.close()
  } finally {
    workspace.cleanup()
  }
})

test('integrity verification reports missing blobs for known versions', () => {
  const workspace = createWorkspace()
  try {
    const store = workspace.open()
    createProject(store, 'proj-a')
    const ref = ingestText(store, 'proj-a', 'will-be-lost')
    const blobPath = join(workspace.mediaRoot, 'proj-a', 'objects', ref.digest.slice(0, 2), ref.digest)
    rmSync(blobPath)
    const integrity = store.verifyMediaIntegrity('proj-a')
    assert.equal(integrity.ok, false)
    assert.equal(integrity.missingBlobs.length, 1)
    assert.equal(integrity.missingBlobs[0]?.digest, ref.digest)
    expectHostError(() => store.readMedia('proj-a', ref), 'MEDIA_CORRUPT')
    store.close()
  } finally {
    workspace.cleanup()
  }
})

test('rollback copy snapshots database and media and remains readable independently', () => {
  const workspace = createWorkspace()
  try {
    const store = workspace.open()
    createProject(store, 'proj-a')
    const ref = ingestText(store, 'proj-a', 'snapshot-media')
    const plan = makePlan({ clipRefs: [ref] })
    const digest = computePlanDigest(plan)
    store.submitCommand('proj-a', planCmd('proj-a', 0, plan, 'cmd-plan'))
    store.submitCommand('proj-a', {
      id: 'cmd-confirm',
      projectId: 'proj-a',
      expectedRev: 1,
      type: 'Confirm',
      payload: { planRev: 1 },
      scope: ['project:proj-a'],
      planDigest: digest,
    })
    const copy = store.createRollbackCopy(workspace.rollbackDir)
    assert.ok(existsSync(copy.dbPath))
    const copyStore = openHostDb({ dbPath: copy.dbPath, mediaRoot: copy.mediaRoot })
    try {
      assert.equal(copyStore.getProject('proj-a').rev, 2)
      assert.equal(copyStore.getProject('proj-a').planDigest, digest)
      assert.equal(copyStore.listEvents('proj-a').length, 2)
      assert.equal(copyStore.listOutbox('proj-a').length, 1)
      assert.equal(copyStore.getClip('proj-a', 'clip-1')?.intent, 'original shot')
      assert.equal(new TextDecoder().decode(copyStore.readMedia('proj-a', ref).bytes), 'snapshot-media')
      assert.equal(copyStore.verifyMediaIntegrity('proj-a').ok, true)

      store.submitCommand('proj-a', editClipCmd('proj-a', 2, 'clip-1', { intent: 'after snapshot' }))
      ingestText(store, 'proj-a', 'second-media')
      assert.equal(store.getProject('proj-a').rev, 3)
      assert.equal(copyStore.getProject('proj-a').rev, 2)
      assert.equal(copyStore.getClip('proj-a', 'clip-1')?.intent, 'original shot')
      assert.equal(copyStore.listVersions('proj-a').length, 1)
    } finally {
      copyStore.close()
    }
    store.close()
  } finally {
    workspace.cleanup()
  }
})

test('media reads are isolated per project for identical version identifiers', () => {
  const workspace = createWorkspace()
  try {
    const store = workspace.open()
    createProject(store, 'proj-a')
    createProject(store, 'proj-b')
    const a = ingestText(store, 'proj-a', 'project-a-bytes', {
      resourceId: 'res-1',
      versionId: 'ver-1',
    })
    const b = ingestText(store, 'proj-b', 'project-b-bytes', {
      resourceId: 'res-1',
      versionId: 'ver-1',
    })
    assert.equal(new TextDecoder().decode(store.readMedia('proj-a', a).bytes), 'project-a-bytes')
    assert.equal(new TextDecoder().decode(store.readMedia('proj-b', b).bytes), 'project-b-bytes')
    const refFromB: Ref = b
    expectHostError(() => store.readMedia('proj-a', refFromB), 'MEDIA_NOT_FOUND')
    assert.equal(store.verifyMediaIntegrity('proj-a').ok, true)
    assert.equal(store.verifyMediaIntegrity('proj-b').ok, true)
    store.close()
  } finally {
    workspace.cleanup()
  }
})
