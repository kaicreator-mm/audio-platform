"""Add the human-gated QC result table; values are never inferred by code."""

revision = "0011_qc_results"
down_revision = "0010_upload_sessions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    from infra.postgres.alembic.ddl import qc_results

    qc_results()


def downgrade() -> None:
    pass
