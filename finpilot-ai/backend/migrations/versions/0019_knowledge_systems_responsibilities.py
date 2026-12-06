"""etape II : referentiel des systemes d'information et responsabilites structurees (schema additif)

Revision ID: 0019
Revises: 0018
"""

import sqlalchemy as sa
from alembic import op

revision = "0019"
down_revision = "0018"
branch_labels = None
depends_on = None


def _row() -> list[sa.Column]:
    return [
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("created_by", sa.String(100), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("removed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "engagement_id", sa.String(32), sa.ForeignKey("audit_engagement.id"), nullable=False, index=True
        ),
    ]


def _j(name: str, default: str = "[]") -> sa.Column:
    return sa.Column(name, sa.JSON(), nullable=False, server_default=default)


def upgrade() -> None:
    op.create_table(
        "kn_system",
        *_row(),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("kind", sa.String(20), nullable=False, server_default="other"),
        sa.Column("function", sa.Text(), nullable=True),
        sa.Column("business_owner_id", sa.String(32), nullable=True),
        sa.Column("technical_owner", sa.String(200), nullable=True),
        _j("cycle_keys"),
        _j("process_ids"),
        _j("user_profiles"),
        sa.Column("access_management", sa.Text(), nullable=True),
        _j("interfaces"),
        _j("financial_data"),
        sa.Column("backups", sa.Text(), nullable=True),
        sa.Column("logging", sa.Text(), nullable=True),
        sa.Column("change_procedure", sa.Text(), nullable=True),
        _j("incidents"),
        _j("controls"),
        _j("evidence_ids"),
        _j("sources"),
        _j("field_status", "{}"),
        _j("declared_unknown"),
    )
    op.create_table(
        "kn_responsibility",
        *_row(),
        sa.Column("actor_id", sa.String(32), nullable=False, index=True),
        sa.Column("activity", sa.String(300), nullable=False),
        sa.Column("category", sa.String(20), nullable=False),
        sa.Column("basis", sa.String(10), nullable=False, server_default="declared"),
        sa.Column("cycle_key", sa.String(40), nullable=True),
        sa.Column("process_id", sa.String(32), nullable=True),
        sa.Column("node_id", sa.String(40), nullable=True),
        _j("shared_with"),
        sa.Column("valid_from", sa.Date(), nullable=True),
        sa.Column("valid_to", sa.Date(), nullable=True),
        sa.Column("delegated_from_id", sa.String(32), nullable=True),
        _j("sources"),
        _j("evidence_ids"),
        sa.Column("comment", sa.Text(), nullable=True),
    )


def downgrade() -> None:
    op.drop_table("kn_responsibility")
    op.drop_table("kn_system")
