import assert from 'node:assert/strict'
import { join } from 'node:path'
import { DatabaseSync } from 'node:sqlite'
import test from 'node:test'
import { MIGRATIONS, migrate, schemaVersion } from '../../apps/host/db/index.ts'
import {
  createProject,
  createWorkspace,
  editClipCmd,
  expectHostError,
  ingestText,
  makePlan,
  planCmd,
  sha256Hex,
} from './helpers.ts'

const L3_TABLES = [
  'projects',
  'events',
  'commands',
  'tracks',
  'clips',
  'facts',
  'links',
  'plans',
  'tasks',
  'runs',
  'outbox',
  'resources',
  'versions',
  'candidates',
  'checks',
  'conversations',
  'messages',
  'drafts',
  'experiences',
]

function rawOpen(path: string): DatabaseSync {
  const db = new DatabaseSync(path)
  db.exec('PRAGMA busy_timeout = 5000')
  return db
}

function rawCommand(db: DatabaseSync, projectId: string, id: string): void {
  db.prepare(
    `INSERT INTO commands (project_id, id, input_hash, type, result, command_json, created_at)
     VALUES (?, ?, ?, ?, ?, ?, ?)`,
  ).run(projectId, id, sha256Hex(id), 'SetFact', '{}', '{}', '2027-01-01T00:00:00.000Z')
}

test('fresh database migrates through every migration and re-migrates idempotently', () => {
  const workspace = createWorkspace()
  try {
    const store = workspace.open()
    store.close()
    const raw = rawOpen(workspace.dbPath)
    try {
      const versions = raw
        .prepare('SELECT version FROM schema_migrations ORDER BY version')
        .all() as Array<{ version: number }>
      assert.deepEqual(
        versions.map((row) => row.version),
        MIGRATIONS.map((migration) => migration.version),
      )
      assert.equal(schemaVersion(raw), MIGRATIONS[MIGRATIONS.length - 1]?.version)
      const userVersion = raw.prepare('PRAGMA user_version').get() as { user_version: number }
      assert.equal(userVersion.user_version, schemaVersion(raw))
      const before = raw.prepare('SELECT COUNT(*) AS count FROM schema_migrations').get() as {
        count: number
      }
      const applied = migrate(raw)
      assert.equal(applied.applied.length, 0)
      const after = raw.prepare('SELECT COUNT(*) AS count FROM schema_migrations').get() as {
        count: number
      }
      assert.equal(after.count, before.count)
      const tables = raw
        .prepare(
          `SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%' ORDER BY name`,
        )
        .all() as Array<{ name: string }>
      const names = new Set(tables.map((row) => row.name))
      for (const table of L3_TABLES) {
        assert.ok(names.has(table), `missing table ${table}`)
      }
    } finally {
      raw.close()
    }
  } finally {
    workspace.cleanup()
  }
})

test('migration upgrades an existing version-1 database incrementally', () => {
  const workspace = createWorkspace()
  try {
    const raw = rawOpen(join(workspace.root, 'incremental.db'))
    try {
      const v1 = migrate(raw, { targetVersion: 1 })
      assert.deepEqual(v1.applied, [1])
      assert.equal(schemaVersion(raw), 1)
      assert.equal(v1.to, 1)
      const upgrade = migrate(raw)
      assert.deepEqual(upgrade.applied, MIGRATIONS.filter((m) => m.version > 1).map((m) => m.version))
      assert.equal(upgrade.from, 1)
      assert.equal(upgrade.to, schemaVersion(raw))
      const trigger = raw
        .prepare(`SELECT name FROM sqlite_master WHERE type = 'trigger' AND name = 'versions_immutable_update'`)
        .get() as { name: string } | undefined
      assert.equal(trigger?.name, 'versions_immutable_update')
    } finally {
      raw.close()
    }
  } finally {
    workspace.cleanup()
  }
})

test('unique constraints are scoped to project_id prefixes and reject duplicates', () => {
  const workspace = createWorkspace()
  try {
    const store = workspace.open()
    createProject(store, 'proj-a')
    createProject(store, 'proj-b')
    const refA = ingestText(store, 'proj-a', 'alpha', {
      resourceId: 'res-shared',
      versionId: 'ver-shared',
    })
    const refB = ingestText(store, 'proj-b', 'beta', {
      resourceId: 'res-shared',
      versionId: 'ver-shared',
    })
    assert.equal(refA.resourceId, refB.resourceId)
    assert.equal(refA.versionId, refB.versionId)
    assert.notEqual(refA.digest, refB.digest)
    assert.equal(new TextDecoder().decode(store.readMedia('proj-a', refA).bytes), 'alpha')
    assert.equal(new TextDecoder().decode(store.readMedia('proj-b', refB).bytes), 'beta')
    expectHostError(() => store.readMedia('proj-a', refB), 'MEDIA_NOT_FOUND')

    const plan = makePlan()
    const sharedPlanCmd = {
      ...planCmd('proj-a', 0, plan, 'cmd-shared-plan'),
      projectId: 'proj-b',
      scope: ['project:proj-b'],
    }
    store.submitCommand('proj-a', planCmd('proj-a', 0, plan, 'cmd-shared-plan'))
    store.submitCommand('proj-b', sharedPlanCmd)
    assert.equal(store.getProject('proj-a').rev, 1)
    assert.equal(store.getProject('proj-b').rev, 1)
    assert.equal(store.listEvents('proj-a').length, 1)
    assert.equal(store.listEvents('proj-b').length, 1)
    assert.equal(store.listEvents('proj-a')[0]?.seq, 1)
    assert.equal(store.listEvents('proj-b')[0]?.seq, 1)
    store.close()

    const raw = rawOpen(workspace.dbPath)
    try {
      raw.exec('PRAGMA foreign_keys = ON')
      // events(project, seq) unique
      rawCommand(raw, 'proj-a', 'raw-cmd-1')
      rawCommand(raw, 'proj-a', 'raw-cmd-2')
      const insertEvent = raw.prepare(
        `INSERT INTO events (project_id, seq, command_id, type, input_hash, body, event_json, created_at)
         VALUES (?, ?, ?, ?, ?, ?, ?, ?)`,
      )
      let eventSeq = 2
      insertEvent.run('proj-a', eventSeq, 'raw-cmd-1', 'FactSet', sha256Hex('x'), '{}', '{}', '')
      assert.throws(
        () =>
          insertEvent.run(
            'proj-a',
            eventSeq,
            'raw-cmd-2',
            'FactSet',
            sha256Hex('y'),
            '{}',
            '{}',
            '',
          ),
        /UNIQUE constraint failed/u,
      )
      eventSeq += 1
      // same seq in another project is independent
      rawCommand(raw, 'proj-b', 'raw-cmd-1')
      insertEvent.run('proj-b', eventSeq, 'raw-cmd-1', 'FactSet', sha256Hex('x'), '{}', '{}', '')

      // commands(project, id) unique
      assert.throws(() => rawCommand(raw, 'proj-a', 'raw-cmd-1'), /UNIQUE constraint failed/u)

      // versions(resource, id) unique within a project, independent across projects
      const insertVersion = raw.prepare(
        `INSERT INTO versions (project_id, resource_id, id, digest, content_type, byte_length, source_kind, created_seq, created_at)
         VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)`,
      )
      const rawDigest = sha256Hex('raw-version')
      insertVersion.run('proj-a', 'res-shared', 'ver-raw', rawDigest, 'audio/wav', 1, 'import', 0, '')
      assert.throws(
        () =>
          insertVersion.run(
            'proj-a',
            'res-shared',
            'ver-raw',
            rawDigest,
            'audio/wav',
            1,
            'import',
            0,
            '',
          ),
        /UNIQUE constraint failed/u,
      )
      raw.exec(`INSERT INTO resources (project_id, id, kind, created_seq, created_at)
                VALUES ('proj-b', 'res-b-only', 'media', 0, '')`)
      insertVersion.run('proj-b', 'res-b-only', 'ver-b-only', rawDigest, 'audio/wav', 1, 'import', 0, '')

      // cross-project accepted pointer is rejected by the composite foreign key
      raw.exec(`INSERT INTO tracks (project_id, id, role, created_seq, created_at)
                VALUES ('proj-a', 'track-a', 'shot', 0, '')`)
      assert.throws(
        () =>
          raw.prepare(
            `INSERT INTO clips (project_id, id, track_id, role, span_start, span_end, source_in, intent,
               accepted_resource_id, accepted_version_id, accepted_digest, updated_rev)
             VALUES ('proj-a', 'clip-x', 'track-a', 'shot', 0, 10, 0, 'x', 'res-b-only', 'ver-b-only', ?, 1)`,
          ).run(rawDigest),
        /FOREIGN KEY constraint failed/u,
      )
    } finally {
      raw.close()
    }
  } finally {
    workspace.cleanup()
  }
})

test('resource versions and events are immutable and outbox effect keys are unique', () => {
  const workspace = createWorkspace()
  try {
    const store = workspace.open()
    createProject(store, 'proj-a')
    const ref = ingestText(store, 'proj-a', 'media-bytes')
    const plan = makePlan({ clipRefs: [ref] })
    store.submitCommand('proj-a', planCmd('proj-a', 0, plan, 'cmd-plan'))
    store.close()

    const raw = rawOpen(workspace.dbPath)
    try {
      raw.exec('PRAGMA foreign_keys = ON')
      assert.throws(
        () => raw.prepare(`UPDATE versions SET digest = ? WHERE project_id = 'proj-a'`).run(sha256Hex('x')),
        /VERSION_IMMUTABLE/u,
      )
      assert.throws(
        () => raw.prepare(`DELETE FROM versions WHERE project_id = 'proj-a'`).run(),
        /VERSION_IMMUTABLE/u,
      )
      assert.throws(
        () => raw.prepare(`UPDATE events SET body = '{}' WHERE project_id = 'proj-a'`).run(),
        /EVENT_IMMUTABLE/u,
      )
      assert.throws(
        () => raw.prepare(`DELETE FROM events WHERE project_id = 'proj-a'`).run(),
        /EVENT_IMMUTABLE/u,
      )
      // same version id with different bytes is refused at the store layer, not overwritten
    } finally {
      raw.close()
    }

    const reopened = workspace.open()
    try {
      expectHostError(
        () =>
          reopened.ingestMedia('proj-a', {
            bytes: new TextEncoder().encode('media-bytes-different'),
            contentType: 'audio/wav',
            resourceId: ref.resourceId,
            versionId: ref.versionId,
          }),
        'IDEMPOTENCY_CONFLICT',
      )
      assert.equal(reopened.readMedia('proj-a', ref).bytes.length, 'media-bytes'.length)
      const versions = reopened.listVersions('proj-a')
      assert.equal(versions.length, 1)
      assert.equal(versions[0]?.digest, ref.digest)

      const edit = editClipCmd('proj-a', 1, 'clip-1', { intent: 'edited' }, 'cmd-edit')
      reopened.submitCommand('proj-a', edit)
      const outbox = reopened.listOutbox('proj-a')
      assert.equal(outbox.length, 0)
      // create an outbox row through a real Confirm flow in a second project
      createProject(reopened, 'proj-b')
      const planB = makePlan()
      reopened.submitCommand('proj-b', planCmd('proj-b', 0, planB, 'cmd-plan-b'))
      const digestB = reopened.getProject('proj-b').planDigest
      assert.ok(digestB)
      reopened.submitCommand('proj-b', {
        id: 'cmd-confirm-b',
        projectId: 'proj-b',
        expectedRev: 1,
        type: 'Confirm',
        payload: { planRev: 1 },
        scope: ['project:proj-b'],
        planDigest: digestB,
      })
      const entries = reopened.listOutbox('proj-b')
      assert.equal(entries.length, 1)
      const entry = entries[0]
      assert.ok(entry)
      const raw = rawOpen(workspace.dbPath)
      try {
        assert.throws(
          () =>
            raw
              .prepare(
                `INSERT INTO outbox (effect_key, project_id, task_id, run_id, kind, status, payload,
                   created_seq, created_at, updated_at)
                 VALUES (?, 'proj-b', ?, ?, 'task', 'pending', '{}', 2, '', '')`,
              )
              .run(entry.effectKey, entry.taskId, entry.runId),
          /UNIQUE constraint failed/u,
        )
      } finally {
        raw.close()
      }
    } finally {
      reopened.close()
    }
  } finally {
    workspace.cleanup()
  }
})
