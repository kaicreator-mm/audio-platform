"""Create durable jobs and append-only audit records."""

revision = "0007_jobs_audit"
down_revision = "0006_artifact_links"
branch_labels = None
depends_on = None


def upgrade() -> None:
    from infra.postgres.alembic.ddl import jobs_and_audit

    jobs_and_audit()


def downgrade() -> None:
    pass
