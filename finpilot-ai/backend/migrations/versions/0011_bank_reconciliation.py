"""rapprochement bancaire : releves importes, lignes, decisions de pointage (ajouts non destructifs)

Revision ID: 0011
Revises: 0010
"""
import sqlalchemy as sa
from alembic import op

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "audit_bank_statement",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("engagement_id", sa.String(32), sa.ForeignKey("audit_engagement.id"), nullable=False),
        sa.Column("account", sa.String(20), nullable=False),
        sa.Column("bank_label", sa.String(200), nullable=True),
        sa.Column("period_from", sa.Date(), nullable=False),
        sa.Column("period_to", sa.Date(), nullable=False),
        sa.Column("opening_balance", sa.Text(), nullable=False),
        sa.Column("closing_balance", sa.Text(), nullable=False),
        sa.Column("source_name", sa.String(300), nullable=False),
        sa.Column("source_sha256", sa.String(64), nullable=False),
        sa.Column("created_by", sa.String(100), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_audit_bank_statement_engagement_id", "audit_bank_statement", ["engagement_id"])
    op.create_table(
        "audit_bank_line",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("statement_id", sa.String(32), sa.ForeignKey("audit_bank_statement.id"), nullable=False),
        sa.Column("line_no", sa.Integer(), nullable=False),
        sa.Column("op_date", sa.Date(), nullable=False),
        sa.Column("label", sa.Text(), nullable=True),
        sa.Column("amount", sa.Text(), nullable=False),
    )
    op.create_index("ix_audit_bank_line_statement_id", "audit_bank_line", ["statement_id"])
    op.create_table(
        "audit_bank_match",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("statement_id", sa.String(32), sa.ForeignKey("audit_bank_statement.id"), nullable=False),
        sa.Column("kind", sa.String(10), nullable=False),
        sa.Column("bank_line_id", sa.String(32), nullable=True),
        sa.Column("entry_source_row", sa.Integer(), nullable=True),
        sa.Column("category", sa.String(30), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("data_version_id", sa.String(32), nullable=True),
        sa.Column("created_by", sa.String(100), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_by", sa.String(100), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_audit_bank_match_statement_id", "audit_bank_match", ["statement_id"])


def downgrade() -> None:
    op.drop_table("audit_bank_match")
    op.drop_table("audit_bank_line")
    op.drop_table("audit_bank_statement")
