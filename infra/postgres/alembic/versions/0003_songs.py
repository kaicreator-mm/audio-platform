"""Create the song catalog table."""

revision = "0003_songs"
down_revision = "0002_operators"
branch_labels = None
depends_on = None


def upgrade() -> None:
    from infra.postgres.alembic.ddl import songs

    songs()


def downgrade() -> None:
    pass
