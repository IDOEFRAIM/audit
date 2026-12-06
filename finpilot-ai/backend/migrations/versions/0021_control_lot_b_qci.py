"""etape III LOT B : questionnaire de controle interne (schema additif)

Revision ID: 0021
Revises: 0020
"""

import sqlalchemy as sa
from alembic import op

revision = "0021"
down_revision = "0020"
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
        "ic_qci_item",
        *_row(),
        sa.Column("code", sa.String(40), nullable=False),
        sa.Column("kind", sa.String(12), nullable=False, server_default="library"),
        sa.Column("parent_id", sa.String(32), nullable=True),
        sa.Column("theme_key", sa.String(10), nullable=True),
        sa.Column("domain", sa.String(2), nullable=True),
        sa.Column("question", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("instructions", sa.Text(), nullable=True),
        _j("typical_evidence"),
        _j("suggested_followups"),
        sa.Column("objective_hint", sa.String(300), nullable=True),
        _j("assertions"),
        _j("cycle_keys"),
        _j("process_ids"),
        sa.Column("origin", sa.String(24), nullable=False, server_default="finpilot_proposal"),
        sa.Column("library_code", sa.String(10), nullable=True),
        sa.Column("library_version", sa.Integer(), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        _j("text_history"),
        sa.Column("scope_state", sa.String(10), nullable=False, server_default="proposed"),
        sa.Column("scope_reason", sa.Text(), nullable=True),
        sa.Column("scope_by", sa.String(100), nullable=True),
        sa.Column("position", sa.Integer(), nullable=False, server_default="0"),
    )
    op.create_index("uq_ic_qci_item_code", "ic_qci_item", ["engagement_id", "code"], unique=True)
    op.create_table(
        "ic_qci_answer",
        *_row(),
        sa.Column("item_id", sa.String(32), nullable=False),
        sa.Column("item_version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("value", sa.String(12), nullable=False, server_default="not_filled"),
        sa.Column("flag", sa.String(14), nullable=True),
        sa.Column("basis", sa.String(12), nullable=True),
        sa.Column("declared_by", sa.String(200), nullable=True),
        sa.Column("observation", sa.Text(), nullable=True),
        sa.Column("justification", sa.Text(), nullable=True),
        _j("source_refs"),
        _j("evidence_ids"),
        _j("control_ids"),
        _j("risk_ids"),
        _j("objective_ids"),
        _j("contradiction_refs"),
        _j("missing_info"),
        sa.Column("no_control_identified", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("answered_by", sa.String(100), nullable=True),
        sa.Column("answered_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("review_state", sa.String(10), nullable=False, server_default="draft"),
        sa.Column("review_by", sa.String(100), nullable=True),
        sa.Column("review_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("review_note", sa.Text(), nullable=True),
        _j("history"),
    )
    op.create_index("uq_ic_qci_answer_item", "ic_qci_answer", ["item_id"], unique=True)
    op.create_table(
        "ic_qci_followup",
        *_row(),
        sa.Column("item_id", sa.String(32), nullable=True, index=True),
        sa.Column("kind", sa.String(24), nullable=False),
        sa.Column("title", sa.String(300), nullable=False),
        sa.Column("detail", sa.Text(), nullable=True),
        sa.Column("status", sa.String(10), nullable=False, server_default="open"),
        sa.Column("resolution", sa.Text(), nullable=True),
        sa.Column("control_id", sa.String(32), nullable=True),
        sa.Column("kn_item_id", sa.String(32), nullable=True),
        _j("source_refs"),
        _j("answer_snapshot", "{}"),
    )
    op.create_table(
        "ic_qci_dossier",
        sa.Column("engagement_id", sa.String(32), sa.ForeignKey("audit_engagement.id"), primary_key=True),
        sa.Column("status", sa.String(10), nullable=False, server_default="draft"),
        sa.Column("version", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("reviewer", sa.String(100), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        _j("reserves"),
        _j("snapshot", "{}"),
        _j("history"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )


    op.create_table(
        "ic_qci_theme_link",
        *_row(),
        sa.Column("theme_key", sa.String(10), nullable=False),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("source_id", sa.String(32), nullable=False),
        sa.Column("ref", sa.String(80), nullable=False, server_default=""),
        sa.Column("note", sa.Text(), nullable=True),
    )
    op.create_index(
        "uq_ic_qci_theme_link", "ic_qci_theme_link", ["engagement_id", "theme_key", "kind", "source_id", "ref"], unique=True
    )


def downgrade() -> None:
    op.drop_index("uq_ic_qci_theme_link", table_name="ic_qci_theme_link")
    op.drop_table("ic_qci_theme_link")
    op.drop_table("ic_qci_dossier")
    op.drop_table("ic_qci_followup")
    op.drop_index("uq_ic_qci_answer_item", table_name="ic_qci_answer")
    op.drop_table("ic_qci_answer")
    op.drop_index("uq_ic_qci_item_code", table_name="ic_qci_item")
    op.drop_table("ic_qci_item")
