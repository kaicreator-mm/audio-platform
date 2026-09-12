"""Persist dispatch lease ownership for duplicate-safe RQ publishing.

Two dispatcher processes can select the same eligible job in the same tick.
Without a durable claim, both can publish the same job id to RQ before the
row-level CAS rejects the loser.  These additive fields give the dispatcher a
database-visible lease: an owner token plus an expiry; a competing dispatcher
either cannot acquire the row or can only take it over after the lease
expires, and a stale lease is a crash-recoverable state rather than a
permanent claim.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0016_dispatch_lease_fields"
down_revision = "0015_performance_orders"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing = {column["name"] for column in inspector.get_columns("jobs")}
    additions = {
        "dispatch_owner": sa.Column("dispatch_owner", sa.String(length=200), nullable=True),
        "dispatch_lease_at": sa.Column("dispatch_lease_at", sa.String(length=40), nullable=True),
    }
    for name, column in additions.items():
        if name not in existing:
            op.add_column("jobs", column)


def downgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    existing = {column["name"] for column in inspector.get_columns("jobs")}
    for name in ("dispatch_owner", "dispatch_lease_at"):
        if name in existing:
            op.drop_column("jobs", name)
