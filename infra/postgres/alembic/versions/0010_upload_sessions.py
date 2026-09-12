"""Create local upload-session state for safe asset ingestion."""

revision = "0010_upload_sessions"
down_revision = "0009_eval_ratings"
branch_labels = None
depends_on = None


def upgrade() -> None:
    from infra.postgres.alembic.ddl import upload_sessions

    upload_sessions()


def downgrade() -> None:
    pass
