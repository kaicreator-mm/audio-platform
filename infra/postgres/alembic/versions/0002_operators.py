"""Create the explicit internal-app tables after the foundation bridge."""

revision = "0002_operators"
down_revision = "0001_phase2_foundation_baseline"
branch_labels = None
depends_on = None


def upgrade() -> None:
    from infra.postgres.alembic.ddl import operators

    operators()


def downgrade() -> None:
    # Tables are shared with compatibility adapters; no implicit destructive
    # downgrade is allowed. Use an explicit, reviewed migration if required.
    pass
