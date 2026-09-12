"""Add durable performance recording orders."""

revision = "0015_performance_orders"
down_revision = "0014_upload_storage_fields"
branch_labels = None
depends_on = None


def upgrade() -> None:
    from infra.postgres.alembic.ddl import performance_orders

    performance_orders()


def downgrade() -> None:
    pass
