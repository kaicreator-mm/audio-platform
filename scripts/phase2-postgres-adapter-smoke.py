"""Exercise the DB-API adapters against the local PostgreSQL compose service.

Run this from a disposable Docker environment; psycopg is intentionally not a
workspace dependency of the provider-neutral adapter package.
"""

from __future__ import annotations

import os
import uuid

from adapters import EventConflict, QuotaError, StageEvent
from adapters.storage import (
    AggregateSnapshot,
    PostgresAggregateStore,
    PostgresArtifactStore,
    PostgresEventOutbox,
    PostgresQuotaLedger,
)
from media_core import ArtifactBlob


def main() -> None:
    import psycopg

    database_url = os.environ.get(
        "APX_DATABASE_URL", "postgresql://postgres@postgres:5432/postgres"
    )
    run_id = uuid.uuid4().hex[:12]
    version_id = f"smoke-version-{run_id}"
    artifact_id = f"smoke-artifact-{run_id}"
    aggregate_id = f"aggregate-{run_id}"
    tenant_id = f"smoke-tenant-{run_id}"
    operation_id = f"smoke-op-{run_id}"
    with psycopg.connect(database_url) as connection:
        connection.execute(
            """
            INSERT INTO track_versions(id, work_id, assets_json)
            VALUES ('smoke-version-1', 'smoke-work-1', '[]'::jsonb)
            """.replace("smoke-version-1", version_id).replace(
                "smoke-work-1", f"smoke-work-{run_id}"
            )
        )

        blob = ArtifactBlob(
            id=artifact_id,
            type="music.artifact.mix",
            producer="smoke",
            model_checkpoint="deterministic",
            preprocessing_version="v1",
            input_audio_hash="a" * 64,
            schema_version="1",
            payload_uri="s3://primary/smoke-artifact.json",
            payload_hash="b" * 64,
            parameters={"smoke": True},
        )
        artifacts = PostgresArtifactStore(connection)
        assert artifacts.put(blob, version_id).cache_key == blob.cache_key
        assert artifacts.has(version_id, blob.type)

        aggregate = PostgresAggregateStore(connection)
        aggregate.save(AggregateSnapshot("smoke", aggregate_id, 0, {"ready": True}))
        assert aggregate.load("smoke", aggregate_id).revision == 0  # type: ignore[union-attr]

        event = StageEvent.create(
            aggregate_type="smoke",
            aggregate_id=aggregate_id,
            stage="noop",
            occurred_at="2026-08-27T00:00:00+00:00",
            payload={"version_id": version_id},
        )
        outbox = PostgresEventOutbox(connection)
        assert outbox.append(event)
        assert not outbox.append(event)
        conflicting_event = StageEvent.create(
            aggregate_type="smoke",
            aggregate_id=aggregate_id,
            stage="noop",
            occurred_at="2026-08-27T00:00:01+00:00",
            payload={"version_id": f"different-{run_id}"},
            event_id=f"smoke-event-conflict-{run_id}",
            idempotency_key=event.idempotency_key,
        )
        try:
            outbox.append(conflicting_event)
        except EventConflict:
            pass
        else:
            raise AssertionError("outbox must reject idempotency-key content drift")
        assert any(item.event_id == event.event_id for item in outbox.pending())
        outbox.acknowledge(event.event_id)
        assert all(item.event_id != event.event_id for item in outbox.pending())

        quotas = PostgresQuotaLedger(connection)
        quotas.configure(tenant_id, "smoke-units", 10)
        reservation = quotas.reserve(tenant_id, "smoke-units", operation_id, 4)
        quotas.commit(reservation.id)
        assert quotas.snapshot(tenant_id, "smoke-units").used == 4
        try:
            quotas.configure(tenant_id, "smoke-units", 3)
        except QuotaError:
            pass
        else:
            raise AssertionError("quota configuration must not erase committed usage")

    print("phase2 postgres adapters: PASS")


if __name__ == "__main__":
    main()
