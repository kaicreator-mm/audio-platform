"""Create the activity projection beside the existing operation aggregate."""

revision = "0005_transform_operations"
down_revision = "0004_asset_version_graph"
branch_labels = None
depends_on = None


def upgrade() -> None:
    from infra.postgres.alembic.ddl import activities

    activities()


def downgrade() -> None:
    pass
