"""Create assets and relational links for the accepted version graph."""

revision = "0004_asset_version_graph"
down_revision = "0003_songs"
branch_labels = None
depends_on = None


def upgrade() -> None:
    from infra.postgres.alembic.ddl import assets_and_links

    assets_and_links()


def downgrade() -> None:
    pass
