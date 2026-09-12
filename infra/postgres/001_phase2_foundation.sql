-- Phase 2 foundation schema.
--
-- JSON payloads are written by application adapters through media_core's
-- canonical encoder. PostgreSQL JSONB preserves/query-checks the payload but
-- is not a second hash encoder. Content tables are append-only; lifecycle,
-- preferences and publication/outbox delivery state are the mutable records.

CREATE TABLE IF NOT EXISTS phase2_schema_migrations (
    version TEXT PRIMARY KEY,
    applied_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS track_versions (
    id TEXT PRIMARY KEY CHECK (id <> ''),
    work_id TEXT NOT NULL CHECK (work_id <> ''),
    assets_json JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS transform_operations (
    id TEXT PRIMARY KEY CHECK (id <> ''),
    type TEXT NOT NULL CHECK (type <> ''),
    output_version_id TEXT NOT NULL UNIQUE REFERENCES track_versions(id),
    execution_record_id TEXT,
    parameters_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS operation_inputs (
    operation_id TEXT NOT NULL REFERENCES transform_operations(id),
    role TEXT NOT NULL CHECK (role <> ''),
    version_id TEXT NOT NULL REFERENCES track_versions(id),
    PRIMARY KEY (operation_id, role)
);

CREATE TABLE IF NOT EXISTS artifact_blobs (
    id TEXT PRIMARY KEY CHECK (id <> ''),
    cache_key CHAR(64) NOT NULL UNIQUE CHECK (cache_key ~ '^[0-9a-f]{64}$'),
    type TEXT NOT NULL CHECK (type <> ''),
    producer TEXT NOT NULL CHECK (producer <> ''),
    model_checkpoint TEXT NOT NULL,
    preprocessing_version TEXT NOT NULL,
    input_audio_hash CHAR(64) NOT NULL CHECK (input_audio_hash ~ '^[0-9a-f]{64}$'),
    schema_version TEXT NOT NULL CHECK (schema_version <> ''),
    payload_uri TEXT NOT NULL CHECK (payload_uri <> ''),
    payload_hash CHAR(64) NOT NULL CHECK (payload_hash ~ '^[0-9a-f]{64}$'),
    parameters_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS version_artifacts (
    version_id TEXT NOT NULL REFERENCES track_versions(id),
    artifact_id TEXT NOT NULL REFERENCES artifact_blobs(id),
    type TEXT NOT NULL CHECK (type <> ''),
    linked_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (version_id, artifact_id)
);

CREATE TABLE IF NOT EXISTS version_lifecycle (
    version_id TEXT PRIMARY KEY REFERENCES track_versions(id),
    state TEXT NOT NULL CHECK (state IN ('draft', 'final')),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS user_version_preferences (
    version_id TEXT NOT NULL REFERENCES track_versions(id),
    user_id TEXT NOT NULL CHECK (user_id <> ''),
    starred BOOLEAN NOT NULL DEFAULT FALSE,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (version_id, user_id)
);

-- Evidence is immutable and is only useful when its exact spec/hash/candidate
-- tuple is retained alongside the run and result hashes.
CREATE TABLE IF NOT EXISTS eval_evidence (
    spec_id TEXT NOT NULL CHECK (spec_id <> ''),
    spec_hash CHAR(64) NOT NULL CHECK (spec_hash ~ '^[0-9a-f]{64}$'),
    candidate TEXT NOT NULL CHECK (candidate <> ''),
    run_id TEXT NOT NULL CHECK (run_id <> ''),
    dataset_hash CHAR(64) NOT NULL CHECK (dataset_hash ~ '^[0-9a-f]{64}$'),
    result_hash CHAR(64) NOT NULL CHECK (result_hash ~ '^[0-9a-f]{64}$'),
    run_ref TEXT NOT NULL CHECK (run_ref <> ''),
    passed BOOLEAN NOT NULL CHECK (passed IS TRUE),
    evidence_json JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (spec_id, spec_hash, candidate, run_id)
);

-- Generic aggregate state keeps the platform schema independent of vertical
-- vocabulary. A vertical adapter maps its own domain record to this row.
CREATE TABLE IF NOT EXISTS domain_aggregates (
    aggregate_type TEXT NOT NULL CHECK (aggregate_type <> ''),
    aggregate_id TEXT NOT NULL CHECK (aggregate_id <> ''),
    revision BIGINT NOT NULL CHECK (revision >= 0),
    state_json JSONB NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (aggregate_type, aggregate_id)
);

-- Outbox rows are written in the same transaction as aggregate state. The
-- unique idempotency key is the database counterpart of StageEvent.
CREATE TABLE IF NOT EXISTS stage_outbox_events (
    event_id TEXT PRIMARY KEY CHECK (event_id <> ''),
    aggregate_type TEXT NOT NULL CHECK (aggregate_type <> ''),
    aggregate_id TEXT NOT NULL CHECK (aggregate_id <> ''),
    stage TEXT NOT NULL CHECK (stage <> ''),
    occurred_at TIMESTAMPTZ NOT NULL,
    idempotency_key TEXT NOT NULL UNIQUE CHECK (idempotency_key <> ''),
    payload_json JSONB NOT NULL,
    published_at TIMESTAMPTZ,
    attempt_count INTEGER NOT NULL DEFAULT 0 CHECK (attempt_count >= 0)
);

CREATE TABLE IF NOT EXISTS object_deletion_audit (
    audit_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    bucket TEXT NOT NULL CHECK (bucket <> ''),
    object_key TEXT NOT NULL CHECK (object_key <> ''),
    object_uri TEXT NOT NULL CHECK (object_uri <> ''),
    object_hash CHAR(64) NOT NULL CHECK (object_hash ~ '^[0-9a-f]{64}$'),
    deleted_at TIMESTAMPTZ NOT NULL,
    reason TEXT NOT NULL CHECK (reason <> '')
);

-- Tenant identifiers are issued by the configured identity provider. Quota
-- limits are explicit configuration, not a product-wide default hidden in
-- application code. Reservation state is mutable; operation_id is the
-- idempotency key for retries.
CREATE TABLE IF NOT EXISTS quota_buckets (
    tenant_id TEXT NOT NULL CHECK (tenant_id <> ''),
    resource TEXT NOT NULL CHECK (resource <> ''),
    limit_units BIGINT NOT NULL CHECK (limit_units >= 0),
    used_units BIGINT NOT NULL DEFAULT 0 CHECK (used_units >= 0),
    reserved_units BIGINT NOT NULL DEFAULT 0 CHECK (reserved_units >= 0),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, resource),
    CHECK (used_units + reserved_units <= limit_units)
);

CREATE TABLE IF NOT EXISTS quota_reservations (
    id TEXT PRIMARY KEY CHECK (id <> ''),
    operation_id TEXT NOT NULL UNIQUE CHECK (operation_id <> ''),
    tenant_id TEXT NOT NULL CHECK (tenant_id <> ''),
    resource TEXT NOT NULL CHECK (resource <> ''),
    amount BIGINT NOT NULL CHECK (amount > 0),
    state TEXT NOT NULL CHECK (state IN ('reserved', 'committed', 'released')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS stage_outbox_pending_idx
    ON stage_outbox_events (occurred_at, event_id)
    WHERE published_at IS NULL;

CREATE INDEX IF NOT EXISTS version_artifacts_type_idx
    ON version_artifacts (version_id, type);

CREATE INDEX IF NOT EXISTS quota_reservations_tenant_idx
    ON quota_reservations (tenant_id, resource, state);

CREATE OR REPLACE FUNCTION reject_immutable_update_or_delete()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
    RAISE EXCEPTION 'table %% is append-only', TG_TABLE_NAME;
END;
$$;

CREATE OR REPLACE FUNCTION validate_version_artifact_type()
RETURNS trigger
LANGUAGE plpgsql
AS $$
DECLARE
    artifact_type TEXT;
BEGIN
    SELECT type INTO artifact_type FROM artifact_blobs WHERE id = NEW.artifact_id;
    IF artifact_type IS NULL OR artifact_type <> NEW.type THEN
        RAISE EXCEPTION 'version artifact type %% does not match artifact %%', NEW.type, NEW.artifact_id;
    END IF;
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS version_artifacts_type_matches ON version_artifacts;
CREATE TRIGGER version_artifacts_type_matches
    BEFORE INSERT OR UPDATE ON version_artifacts
    FOR EACH ROW EXECUTE FUNCTION validate_version_artifact_type();

DROP TRIGGER IF EXISTS track_versions_immutable ON track_versions;
CREATE TRIGGER track_versions_immutable
    BEFORE UPDATE OR DELETE ON track_versions
    FOR EACH ROW EXECUTE FUNCTION reject_immutable_update_or_delete();

DROP TRIGGER IF EXISTS transform_operations_immutable ON transform_operations;
CREATE TRIGGER transform_operations_immutable
    BEFORE UPDATE OR DELETE ON transform_operations
    FOR EACH ROW EXECUTE FUNCTION reject_immutable_update_or_delete();

DROP TRIGGER IF EXISTS operation_inputs_immutable ON operation_inputs;
CREATE TRIGGER operation_inputs_immutable
    BEFORE UPDATE OR DELETE ON operation_inputs
    FOR EACH ROW EXECUTE FUNCTION reject_immutable_update_or_delete();

DROP TRIGGER IF EXISTS artifact_blobs_immutable ON artifact_blobs;
CREATE TRIGGER artifact_blobs_immutable
    BEFORE UPDATE OR DELETE ON artifact_blobs
    FOR EACH ROW EXECUTE FUNCTION reject_immutable_update_or_delete();

DROP TRIGGER IF EXISTS version_artifacts_immutable ON version_artifacts;
CREATE TRIGGER version_artifacts_immutable
    BEFORE UPDATE OR DELETE ON version_artifacts
    FOR EACH ROW EXECUTE FUNCTION reject_immutable_update_or_delete();

DROP TRIGGER IF EXISTS eval_evidence_immutable ON eval_evidence;
CREATE TRIGGER eval_evidence_immutable
    BEFORE UPDATE OR DELETE ON eval_evidence
    FOR EACH ROW EXECUTE FUNCTION reject_immutable_update_or_delete();

DROP TRIGGER IF EXISTS object_deletion_audit_immutable ON object_deletion_audit;
CREATE TRIGGER object_deletion_audit_immutable
    BEFORE UPDATE OR DELETE ON object_deletion_audit
    FOR EACH ROW EXECUTE FUNCTION reject_immutable_update_or_delete();

INSERT INTO phase2_schema_migrations(version)
VALUES ('001_phase2_foundation')
ON CONFLICT (version) DO NOTHING;
