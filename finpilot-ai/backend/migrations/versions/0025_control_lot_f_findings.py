"""etape III LOT F : constats, associations, decisions de consolidation, recommandations, communications, rapports, conclusions par cycle

Migration ADDITIVE : huit nouvelles tables ; aucune table existante n'est modifiee (migrations 0020 a 0024 inchangees).

Revision ID: 0025
Revises: 0024
"""

import sqlalchemy as sa
from alembic import op

revision = "0025"
down_revision = "0024"
branch_labels = None
depends_on = None


def _row() -> list[sa.Column]:
    return [
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("created_by", sa.String(100), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("removed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("engagement_id", sa.String(32), sa.ForeignKey("audit_engagement.id"), nullable=False, index=True),
    ]


def _j(name: str, default: str = "[]") -> sa.Column:
    return sa.Column(name, sa.JSON(), nullable=False, server_default=default)


def _s(name: str, n: int, nullable: bool = True, default: str | None = None) -> sa.Column:
    return sa.Column(name, sa.String(n), nullable=nullable, server_default=default)


def _t(name: str) -> sa.Column:
    return sa.Column(name, sa.Text(), nullable=True)


def _d(name: str) -> sa.Column:
    return sa.Column(name, sa.Date(), nullable=True)


def _dt(name: str) -> sa.Column:
    return sa.Column(name, sa.DateTime(timezone=True), nullable=True)


def _i(name: str, default: str = "1") -> sa.Column:
    return sa.Column(name, sa.Integer(), nullable=False, server_default=default)


def upgrade() -> None:
    op.create_table(
        "ic_finding", *_row(),
        _s("ref", 20, False), sa.Column("title", sa.String(300), nullable=False), _t("description"), _j("categories"), _s("qualification", 14, False, "potential"), _s("origin", 60), _j("cycle_keys"),
        _j("process_ids"), _j("system_ids"), _j("risk_ids"), _j("objective_ids"), _j("control_ids"), _j("evidence_ids"), _j("criterion", "{}"), _j("condition", "{}"), _j("cause", "{}"), _j("effect", "{}"),
        _t("contradictions"), _j("compensating"), _t("scope_text"), _d("period_from"), _d("period_to"), _t("limits"), _j("severity", "{}"), _t("qualification_note"),
        _s("review_state", 10, False, "draft"), _s("review_by", 100), _t("review_note"), _s("communication_state", 12, False, "none"), _s("issue_key", 60), _s("audit_finding_id", 32), _i("version"), _j("history"),
    )  # fmt: skip
    op.create_table(
        "ic_finding_link", *_row(),
        _s("finding_id", 32, False), _s("source_kind", 30, False), _s("source_id", 32, False), _s("source_ref", 120), _s("source_version", 40), _s("fingerprint", 40), _s("label", 300),
        _dt("consulted_at"), sa.Column("reason", sa.Text(), nullable=False), _j("evidence_ids"), _t("limits"), _s("state", 10, False, "active"), _j("history"),
    )  # fmt: skip
    op.create_index("ix_ic_finding_link_finding_id", "ic_finding_link", ["finding_id"])
    op.create_table(
        "ic_consol_decision", *_row(),
        _s("source_kind", 30, False), _s("source_id", 32, False), _s("fingerprint", 40), _s("decision", 14, False), sa.Column("note", sa.Text(), nullable=False), _j("history"),
    )  # fmt: skip
    op.create_table(
        "ic_recommendation", *_row(),
        _s("finding_id", 32, False), _s("ref", 24, False), sa.Column("text", sa.Text(), nullable=False), _t("objective"), _t("concerns"), _t("action"), _s("service", 200), _s("priority", 10),
        _s("owner_proposed", 200), _d("due_proposed"), _t("indicator"), _t("limits"), _j("response", "{}"), _s("followup_id", 32), _i("version"), _j("history"),
    )  # fmt: skip
    op.create_index("ix_ic_recommendation_finding_id", "ic_recommendation", ["finding_id"])
    op.create_table(
        "ic_communication", *_row(),
        _s("finding_id", 32, False), _i("finding_version"), _j("snapshot", "{}"), _s("audit_finding_id", 32), _s("state", 10, False, "prepared"), _s("prepared_by", 100), _s("communicated_by", 100),
        _dt("communicated_at"), _t("channel_note"), _j("history"),
    )  # fmt: skip
    op.create_index("ix_ic_communication_finding_id", "ic_communication", ["finding_id"])
    op.create_table(
        "ic_report", *_row(),
        _s("level", 10, False, "management"), sa.Column("title", sa.String(300), nullable=False), _j("scope", "{}"), _j("content", "{}"), _s("state", 12, False, "draft"), _s("review_by", 100),
        _t("review_note"), _i("version"), _dt("generated_at"), _j("history"),
    )  # fmt: skip
    op.create_table(
        "ic_cycle_conclusion", *_row(),
        _s("cycle_key", 40, False), _s("result", 14, False, "not_concluded"), _t("text"), _t("open_points"), _s("review_state", 10, False, "draft"), _s("review_by", 100), _i("version"), _j("history"),
    )  # fmt: skip


def downgrade() -> None:
    for t in ("ic_cycle_conclusion", "ic_report", "ic_communication", "ic_recommendation", "ic_consol_decision", "ic_finding_link", "ic_finding"):
        op.drop_table(t)
