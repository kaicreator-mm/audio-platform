"""Create durable evaluation runs and their immutable bindings."""

revision = "0008_eval_runs_evidence"
down_revision = "0007_jobs_audit"
branch_labels = None
depends_on = None


def upgrade() -> None:
    from infra.postgres.alembic.ddl import eval_runs_and_evidence

    eval_runs_and_evidence()


def downgrade() -> None:
    pass
