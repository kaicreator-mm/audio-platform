"""Create append-only evaluation ratings."""

revision = "0009_eval_ratings"
down_revision = "0008_eval_runs_evidence"
branch_labels = None
depends_on = None


def upgrade() -> None:
    from infra.postgres.alembic.ddl import ratings

    ratings()


def downgrade() -> None:
    pass
