import { createHash } from 'node:crypto'
import type { DatabaseSync } from 'node:sqlite'
import { HostDbError } from './errors.ts'

export interface Migration {
  version: number
  name: string
  sql: string
}

const V1_SQL = `
CREATE TABLE projects (
  id TEXT PRIMARY KEY,
  rev INTEGER NOT NULL DEFAULT 0 CHECK (rev >= 0),
  head INTEGER NOT NULL DEFAULT 0 CHECK (head >= 0),
  name TEXT NOT NULL,
  mode TEXT NOT NULL CHECK (mode IN ('audio-visual', 'audio')),
  spec TEXT NOT NULL,
  brief TEXT NOT NULL,
  source_refs TEXT NOT NULL DEFAULT '[]',
  plan_rev INTEGER,
  plan_digest TEXT,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

CREATE TABLE commands (
  project_id TEXT NOT NULL REFERENCES projects(id),
  id TEXT NOT NULL,
  input_hash TEXT NOT NULL,
  type TEXT NOT NULL,
  result TEXT NOT NULL,
  command_json TEXT NOT NULL,
  inverse_json TEXT,
  created_at TEXT NOT NULL,
  PRIMARY KEY (project_id, id)
);

CREATE TABLE events (
  project_id TEXT NOT NULL REFERENCES projects(id),
  seq INTEGER NOT NULL CHECK (seq >= 1),
  command_id TEXT NOT NULL,
  type TEXT NOT NULL,
  input_hash TEXT NOT NULL,
  plan_digest TEXT,
  body TEXT NOT NULL,
  event_json TEXT NOT NULL,
  created_at TEXT NOT NULL,
  PRIMARY KEY (project_id, seq),
  UNIQUE (project_id, command_id),
  FOREIGN KEY (project_id, command_id) REFERENCES commands(project_id, id)
);

CREATE TABLE resources (
  project_id TEXT NOT NULL REFERENCES projects(id),
  id TEXT NOT NULL,
  kind TEXT NOT NULL,
  created_seq INTEGER NOT NULL,
  created_at TEXT NOT NULL,
  PRIMARY KEY (project_id, id)
);

CREATE TABLE versions (
  project_id TEXT NOT NULL REFERENCES projects(id),
  resource_id TEXT NOT NULL,
  id TEXT NOT NULL,
  digest TEXT NOT NULL CHECK (length(digest) = 64),
  content_type TEXT NOT NULL,
  byte_length INTEGER NOT NULL CHECK (byte_length >= 0),
  source_kind TEXT NOT NULL,
  source_ref TEXT,
  created_seq INTEGER NOT NULL,
  created_at TEXT NOT NULL,
  PRIMARY KEY (project_id, resource_id, id),
  FOREIGN KEY (project_id, resource_id) REFERENCES resources(project_id, id)
);

CREATE TABLE tracks (
  project_id TEXT NOT NULL REFERENCES projects(id),
  id TEXT NOT NULL,
  role TEXT NOT NULL CHECK (role IN ('shot', 'overlay', 'audio')),
  created_seq INTEGER NOT NULL,
  created_at TEXT NOT NULL,
  PRIMARY KEY (project_id, id)
);

CREATE TABLE clips (
  project_id TEXT NOT NULL REFERENCES projects(id),
  id TEXT NOT NULL,
  track_id TEXT NOT NULL,
  role TEXT NOT NULL CHECK (role IN ('shot', 'overlay', 'audio')),
  span_start INTEGER NOT NULL CHECK (span_start >= 0),
  span_end INTEGER NOT NULL CHECK (span_end > span_start),
  source_in INTEGER NOT NULL CHECK (source_in >= 0),
  intent TEXT NOT NULL,
  constraints TEXT NOT NULL DEFAULT '[]',
  transforms TEXT NOT NULL DEFAULT '{}',
  locked INTEGER NOT NULL DEFAULT 0 CHECK (locked IN (0, 1)),
  references_json TEXT NOT NULL DEFAULT '[]',
  accepted_resource_id TEXT,
  accepted_version_id TEXT,
  accepted_digest TEXT,
  updated_rev INTEGER NOT NULL,
  accepted_rev INTEGER,
  PRIMARY KEY (project_id, id),
  FOREIGN KEY (project_id, track_id) REFERENCES tracks(project_id, id),
  FOREIGN KEY (project_id, accepted_resource_id, accepted_version_id)
    REFERENCES versions(project_id, resource_id, id),
  CHECK (
    (accepted_resource_id IS NULL AND accepted_version_id IS NULL AND accepted_digest IS NULL)
    OR (accepted_resource_id IS NOT NULL AND accepted_version_id IS NOT NULL AND accepted_digest IS NOT NULL)
  )
);

CREATE TABLE facts (
  project_id TEXT NOT NULL REFERENCES projects(id),
  field TEXT NOT NULL,
  value_json TEXT NOT NULL,
  updated_seq INTEGER NOT NULL,
  PRIMARY KEY (project_id, field)
);

CREATE TABLE links (
  project_id TEXT NOT NULL REFERENCES projects(id),
  from_id TEXT NOT NULL,
  to_id TEXT NOT NULL,
  kind TEXT NOT NULL,
  field TEXT,
  span_start INTEGER,
  span_end INTEGER,
  hard INTEGER NOT NULL CHECK (hard IN (0, 1)),
  PRIMARY KEY (project_id, from_id, to_id, kind)
);

CREATE TABLE plans (
  project_id TEXT NOT NULL REFERENCES projects(id),
  plan_rev INTEGER NOT NULL CHECK (plan_rev >= 1),
  digest TEXT NOT NULL,
  body TEXT NOT NULL,
  status TEXT NOT NULL CHECK (status IN ('draft', 'validated', 'confirmed', 'superseded', 'cancelled')),
  created_seq INTEGER NOT NULL,
  confirmed_seq INTEGER,
  PRIMARY KEY (project_id, plan_rev)
);

CREATE TABLE tasks (
  project_id TEXT NOT NULL REFERENCES projects(id),
  id TEXT NOT NULL,
  plan_rev INTEGER NOT NULL CHECK (plan_rev >= 1),
  dag_index INTEGER NOT NULL CHECK (dag_index >= 0),
  definition_id TEXT NOT NULL,
  version TEXT NOT NULL,
  depends_on TEXT NOT NULL DEFAULT '[]',
  targets TEXT NOT NULL DEFAULT '[]',
  capability_id TEXT NOT NULL,
  inputs TEXT NOT NULL DEFAULT '[]',
  checks TEXT NOT NULL DEFAULT '[]',
  effect TEXT NOT NULL CHECK (effect IN ('pure', 'local', 'provider', 'manual')),
  status TEXT NOT NULL CHECK (status IN ('planned', 'ready', 'running', 'succeeded', 'failed', 'cancelled', 'stale', 'blocked')),
  attempt_intent TEXT,
  updated_seq INTEGER NOT NULL,
  PRIMARY KEY (project_id, id),
  UNIQUE (project_id, plan_rev, dag_index)
);

CREATE TABLE runs (
  project_id TEXT NOT NULL REFERENCES projects(id),
  id TEXT NOT NULL,
  task_id TEXT,
  attempt INTEGER NOT NULL CHECK (attempt >= 1),
  attempt_intent TEXT NOT NULL,
  effect_key TEXT NOT NULL CHECK (length(effect_key) = 64),
  plan_rev INTEGER,
  plan_digest TEXT,
  dag_index INTEGER,
  base_rev INTEGER NOT NULL CHECK (base_rev >= 0),
  input_digest TEXT NOT NULL,
  session_id TEXT NOT NULL,
  status TEXT NOT NULL CHECK (status IN ('queued', 'running', 'succeeded', 'failed', 'cancelled', 'uncertain')),
  lease_owner TEXT,
  lease_expires_at INTEGER,
  provider_request_id TEXT,
  result TEXT,
  error TEXT,
  billed_units INTEGER NOT NULL DEFAULT 0,
  cost_minor INTEGER,
  currency TEXT,
  created_seq INTEGER NOT NULL,
  created_at TEXT NOT NULL,
  started_at TEXT,
  finished_at TEXT,
  PRIMARY KEY (project_id, id),
  UNIQUE (project_id, effect_key),
  FOREIGN KEY (project_id, task_id) REFERENCES tasks(project_id, id)
);

CREATE TABLE outbox (
  effect_key TEXT NOT NULL PRIMARY KEY,
  project_id TEXT NOT NULL REFERENCES projects(id),
  task_id TEXT,
  run_id TEXT NOT NULL,
  kind TEXT NOT NULL CHECK (kind IN ('task', 'export')),
  status TEXT NOT NULL CHECK (status IN ('pending', 'leased', 'uncertain', 'done', 'failed', 'cancelled')),
  payload TEXT NOT NULL,
  lease_owner TEXT,
  lease_expires_at INTEGER,
  attempt_count INTEGER NOT NULL DEFAULT 0,
  dispatched_at INTEGER,
  provider_request_id TEXT,
  result TEXT,
  error TEXT,
  created_seq INTEGER NOT NULL,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL,
  FOREIGN KEY (project_id, run_id) REFERENCES runs(project_id, id)
);

CREATE TABLE candidates (
  project_id TEXT NOT NULL REFERENCES projects(id),
  id TEXT NOT NULL,
  task_id TEXT NOT NULL,
  run_id TEXT NOT NULL,
  base_rev INTEGER NOT NULL,
  input_digest TEXT NOT NULL,
  plan_digest TEXT NOT NULL,
  target_ids TEXT NOT NULL,
  resource_id TEXT NOT NULL,
  version_id TEXT NOT NULL,
  digest TEXT NOT NULL,
  status TEXT NOT NULL CHECK (status IN ('candidate', 'accepted', 'rejected', 'stale', 'superseded')),
  reject_reason TEXT,
  created_seq INTEGER NOT NULL,
  accepted_seq INTEGER,
  created_at TEXT NOT NULL,
  PRIMARY KEY (project_id, id),
  FOREIGN KEY (project_id, task_id) REFERENCES tasks(project_id, id),
  FOREIGN KEY (project_id, run_id) REFERENCES runs(project_id, id),
  FOREIGN KEY (project_id, resource_id, version_id) REFERENCES versions(project_id, resource_id, id)
);

CREATE TABLE checks (
  project_id TEXT NOT NULL REFERENCES projects(id),
  id TEXT NOT NULL,
  candidate_id TEXT,
  target_kind TEXT NOT NULL,
  target_id TEXT NOT NULL,
  rule_id TEXT NOT NULL,
  rule_version TEXT NOT NULL,
  status TEXT NOT NULL CHECK (status IN ('pass', 'fail', 'unknown')),
  metrics TEXT NOT NULL DEFAULT '{}',
  evidence TEXT NOT NULL DEFAULT '{}',
  created_seq INTEGER NOT NULL,
  created_at TEXT NOT NULL,
  PRIMARY KEY (project_id, id)
);

CREATE TABLE conversations (
  project_id TEXT NOT NULL REFERENCES projects(id),
  id TEXT NOT NULL,
  title TEXT NOT NULL DEFAULT '',
  predecessor_id TEXT,
  readonly INTEGER NOT NULL DEFAULT 0 CHECK (readonly IN (0, 1)),
  created_seq INTEGER NOT NULL,
  created_at TEXT NOT NULL,
  closed_at TEXT,
  PRIMARY KEY (project_id, id)
);

CREATE TABLE messages (
  project_id TEXT NOT NULL REFERENCES projects(id),
  conversation_id TEXT NOT NULL,
  id TEXT NOT NULL,
  role TEXT NOT NULL CHECK (role IN ('user', 'assistant')),
  text TEXT NOT NULL,
  client_id TEXT,
  created_seq INTEGER NOT NULL,
  created_at TEXT NOT NULL,
  PRIMARY KEY (project_id, conversation_id, id),
  FOREIGN KEY (project_id, conversation_id) REFERENCES conversations(project_id, id)
);

CREATE TABLE drafts (
  project_id TEXT NOT NULL REFERENCES projects(id),
  id TEXT NOT NULL,
  kind TEXT NOT NULL,
  scope TEXT NOT NULL DEFAULT '[]',
  payload TEXT NOT NULL,
  created_seq INTEGER NOT NULL,
  updated_at TEXT NOT NULL,
  PRIMARY KEY (project_id, id)
);

CREATE TABLE experiences (
  project_id TEXT NOT NULL REFERENCES projects(id),
  id TEXT NOT NULL,
  scene TEXT NOT NULL,
  candidate_id TEXT NOT NULL,
  check_id TEXT NOT NULL,
  recipe_digest TEXT,
  approved INTEGER NOT NULL DEFAULT 0 CHECK (approved IN (0, 1)),
  evidence TEXT NOT NULL DEFAULT '{}',
  created_seq INTEGER NOT NULL,
  created_at TEXT NOT NULL,
  approved_at TEXT,
  PRIMARY KEY (project_id, id)
);

CREATE TABLE history_refs (
  project_id TEXT NOT NULL REFERENCES projects(id),
  seq INTEGER NOT NULL CHECK (seq >= 0),
  source TEXT NOT NULL,
  resource_id TEXT NOT NULL,
  version_id TEXT NOT NULL,
  digest TEXT NOT NULL,
  PRIMARY KEY (project_id, seq, source, resource_id, version_id, digest)
);

CREATE TABLE usage_ledger (
  project_id TEXT NOT NULL REFERENCES projects(id),
  effect_key TEXT NOT NULL,
  run_id TEXT NOT NULL,
  units INTEGER NOT NULL DEFAULT 0,
  cost_minor INTEGER,
  currency TEXT,
  outcome TEXT NOT NULL,
  recorded_at TEXT NOT NULL,
  PRIMARY KEY (project_id, effect_key)
);

CREATE TABLE counters (
  name TEXT PRIMARY KEY,
  value INTEGER NOT NULL CHECK (value >= 0)
);
`

const V2_SQL = `
CREATE TRIGGER versions_immutable_update
BEFORE UPDATE ON versions
BEGIN
  SELECT RAISE(ABORT, 'VERSION_IMMUTABLE');
END;

CREATE TRIGGER versions_immutable_delete
BEFORE DELETE ON versions
BEGIN
  SELECT RAISE(ABORT, 'VERSION_IMMUTABLE');
END;

CREATE TRIGGER events_immutable_update
BEFORE UPDATE ON events
BEGIN
  SELECT RAISE(ABORT, 'EVENT_IMMUTABLE');
END;

CREATE TRIGGER events_immutable_delete
BEFORE DELETE ON events
BEGIN
  SELECT RAISE(ABORT, 'EVENT_IMMUTABLE');
END;

CREATE TRIGGER candidates_binding_immutable
BEFORE UPDATE OF task_id, run_id, base_rev, input_digest, plan_digest, target_ids, resource_id, version_id, digest ON candidates
BEGIN
  SELECT RAISE(ABORT, 'CANDIDATE_BINDING_IMMUTABLE');
END;

CREATE TRIGGER history_refs_immutable_update
BEFORE UPDATE ON history_refs
BEGIN
  SELECT RAISE(ABORT, 'HISTORY_REF_IMMUTABLE');
END;

CREATE TRIGGER history_refs_immutable_delete
BEFORE DELETE ON history_refs
BEGIN
  SELECT RAISE(ABORT, 'HISTORY_REF_IMMUTABLE');
END;

CREATE UNIQUE INDEX messages_client_dedupe
  ON messages(project_id, conversation_id, client_id)
  WHERE client_id IS NOT NULL;
CREATE INDEX clips_project ON clips(project_id);
CREATE INDEX tasks_plan ON tasks(project_id, plan_rev, dag_index);
CREATE INDEX runs_task ON runs(project_id, task_id);
CREATE INDEX outbox_status ON outbox(project_id, status);
CREATE INDEX candidates_task ON candidates(project_id, task_id);
CREATE INDEX history_refs_digest ON history_refs(project_id, digest);
`

export const MIGRATIONS: readonly Migration[] = [
  { version: 1, name: 'initial-host-schema', sql: V1_SQL },
  { version: 2, name: 'immutability-triggers-and-indexes', sql: V2_SQL },
]

export const LATEST_SCHEMA_VERSION = MIGRATIONS[MIGRATIONS.length - 1]?.version ?? 0

export interface MigrateOptions {
  targetVersion?: number
}

export interface MigrateResult {
  from: number
  to: number
  applied: number[]
}

function sqlSha256(sql: string): string {
  return createHash('sha256').update(sql, 'utf8').digest('hex')
}

export function schemaVersion(db: DatabaseSync): number {
  const table = db
    .prepare(`SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'schema_migrations'`)
    .get() as { name: string } | undefined
  if (!table) return 0
  const row = db
    .prepare('SELECT COALESCE(MAX(version), 0) AS version FROM schema_migrations')
    .get() as { version: number }
  return row.version
}

function readUserVersion(db: DatabaseSync): number {
  const row = db.prepare('PRAGMA user_version').get() as { user_version: number }
  return row.user_version
}

export function migrate(db: DatabaseSync, options: MigrateOptions = {}): MigrateResult {
  const from = schemaVersion(db)
  db.exec(`
    CREATE TABLE IF NOT EXISTS schema_migrations (
      version INTEGER PRIMARY KEY,
      name TEXT NOT NULL,
      sql_sha256 TEXT NOT NULL,
      applied_at TEXT NOT NULL
    )
  `)
  const target = options.targetVersion ?? LATEST_SCHEMA_VERSION
  if (!Number.isInteger(target) || target < from || target > LATEST_SCHEMA_VERSION) {
    throw new HostDbError(
      'INVALID_STATE',
      `cannot migrate schema from ${from} to ${target}`,
      { object: 'schema_migrations' },
    )
  }
  const applied: number[] = []
  for (const migration of MIGRATIONS) {
    if (migration.version <= from || migration.version > target) continue
    const current = schemaVersion(db)
    if (migration.version !== current + 1) {
      throw new HostDbError(
        'INVALID_STATE',
        `migration ${migration.version} must follow ${current}`,
        { object: 'schema_migrations' },
      )
    }
    db.exec('BEGIN IMMEDIATE')
    try {
      db.exec(migration.sql)
      db.prepare(
        `INSERT INTO schema_migrations (version, name, sql_sha256, applied_at)
         VALUES (?, ?, ?, ?)`,
      ).run(migration.version, migration.name, sqlSha256(migration.sql), new Date().toISOString())
      db.exec('COMMIT')
    } catch (error) {
      try {
        db.exec('ROLLBACK')
      } catch {
        // transaction may already be closed by SQLite on fatal errors
      }
      throw error
    }
    db.exec(`PRAGMA user_version = ${migration.version}`)
    applied.push(migration.version)
  }
  const to = schemaVersion(db)
  if (readUserVersion(db) !== to && applied.length === 0) {
    db.exec(`PRAGMA user_version = ${to}`)
  }
  return { from, to, applied }
}
