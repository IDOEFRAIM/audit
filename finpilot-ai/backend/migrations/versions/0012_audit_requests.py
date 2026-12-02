"""demandes de pieces (PBC) et circularisation : definitions et journal d'evenements (ajouts non destructifs)

Revision ID: 0012
Revises: 0011
"""
import sqlalchemy as sa
from alembic import op

revision = "0012"
down_revision = "0011"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "audit_request",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("engagement_id", sa.String(32), sa.ForeignKey("audit_engagement.id"), nullable=False),
        sa.Column("kind", sa.String(15), nullable=False),
        sa.Column("cycle", sa.String(40), nullable=True),
        sa.Column("title", sa.String(300), nullable=False),
        sa.Column("counterparty", sa.String(200), nullable=True),
        sa.Column("account", sa.String(20), nullable=True),
        sa.Column("book_balance", sa.Text(), nullable=True),
        sa.Column("due_date", sa.Date(), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("created_by", sa.String(100), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_audit_request_engagement_id", "audit_request", ["engagement_id"])
    op.create_table(
        "audit_request_event",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("request_id", sa.String(32), sa.ForeignKey("audit_request.id"), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("declared_balance", sa.Text(), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("created_by", sa.String(100), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_audit_request_event_request_id", "audit_request_event", ["request_id"])


def downgrade() -> None:
    op.drop_table("audit_request_event")
    op.drop_table("audit_request")
