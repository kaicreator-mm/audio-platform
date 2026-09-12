"""Add performer tasks; rights evidence is required and never inferred."""

revision = "0012_performer_tasks"
down_revision = "0011_qc_results"
branch_labels = None
depends_on = None


def upgrade() -> None:
    from infra.postgres.alembic.ddl import performer_tasks

    performer_tasks()


def downgrade() -> None:
    pass
