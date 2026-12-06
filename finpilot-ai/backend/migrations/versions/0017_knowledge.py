"""etape II : prise de connaissance de l'entite (schema additif)

Revision ID: 0017
Revises: 0016
"""

import sqlalchemy as sa
from alembic import op

revision = "0017"
down_revision = "0016"
branch_labels = None
depends_on = None


def _row() -> list[sa.Column]:
    return [
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("created_by", sa.String(100), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("removed_at", sa.DateTime(timezone=True), nullable=True),
    ]


def _eng() -> sa.Column:
    return sa.Column(
        "engagement_id", sa.String(32), sa.ForeignKey("audit_engagement.id"), nullable=False, index=True
    )


def _j(name: str, default: str = "[]") -> sa.Column:
    return sa.Column(name, sa.JSON(), nullable=False, server_default=default)


def upgrade() -> None:
    op.create_table(
        "kn_sheet",
        sa.Column("engagement_id", sa.String(32), sa.ForeignKey("audit_engagement.id"), primary_key=True),
        _j("fields", "{}"),
        _j("theme_marks", "{}"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "kn_actor",
        *_row(),
        _eng(),
        sa.Column("kind", sa.String(15), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("parent_id", sa.String(32), nullable=True),
        _j("holder_ids"),
        _j("function_ids"),
        sa.Column("role", sa.String(15), nullable=False, server_default="unknown"),
        _j("responsibilities"),
        _j("delegations"),
        _j("cycle_keys"),
        _j("provenance", "{}"),
        sa.Column("comment", sa.Text(), nullable=True),
    )
    op.create_table(
        "kn_evidence",
        *_row(),
        _eng(),
        sa.Column("source_type", sa.String(25), nullable=False),
        sa.Column("title", sa.String(300), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("evidence_date", sa.Date(), nullable=True),
        sa.Column("source_person", sa.String(200), nullable=True),
        sa.Column("collector", sa.String(100), nullable=True),
        sa.Column("document_id", sa.String(32), nullable=True),
        sa.Column("document_version", sa.String(40), nullable=True),
        sa.Column("page_ref", sa.String(100), nullable=True),
        sa.Column("limits", sa.Text(), nullable=True),
        sa.Column("status", sa.String(15), nullable=False, server_default="unverified"),
        _j("links"),
        _j("theme_keys"),
    )
    op.create_table(
        "kn_interview",
        *_row(),
        _eng(),
        sa.Column("title", sa.String(300), nullable=False),
        sa.Column("objective", sa.Text(), nullable=True),
        sa.Column("guide_key", sa.String(20), nullable=True),
        sa.Column("interviewee_id", sa.String(32), nullable=True),
        sa.Column("function", sa.String(200), nullable=True),
        sa.Column("service", sa.String(200), nullable=True),
        _j("participants"),
        sa.Column("lead_auditor_id", sa.String(32), nullable=True),
        sa.Column("planned_date", sa.Date(), nullable=True),
        sa.Column("actual_date", sa.Date(), nullable=True),
        sa.Column("duration_min", sa.Integer(), nullable=True),
        _j("cycle_keys"),
        _j("process_ids"),
        _j("documents_requested"),
        sa.Column("status", sa.String(12), nullable=False, server_default="planned"),
        _j("questions"),
        sa.Column("notes", sa.Text(), nullable=True),
    )
    op.create_table(
        "kn_observation",
        *_row(),
        _eng(),
        sa.Column("title", sa.String(300), nullable=False),
        sa.Column("objective", sa.Text(), nullable=True),
        sa.Column("template_key", sa.String(40), nullable=True),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("place", sa.String(200), nullable=True),
        sa.Column("service", sa.String(200), nullable=True),
        _j("observed_actor_ids"),
        sa.Column("auditor_id", sa.String(32), nullable=True),
        sa.Column("cycle_key", sa.String(40), nullable=True),
        sa.Column("process_id", sa.String(32), nullable=True),
        sa.Column("activity", sa.String(300), nullable=True),
        sa.Column("expected_practice", sa.Text(), nullable=True),
        sa.Column("declared_practice", sa.Text(), nullable=True),
        sa.Column("observed_practice", sa.Text(), nullable=True),
        _j("documents_seen"),
        sa.Column("system_used", sa.String(200), nullable=True),
        _j("controls_observed"),
        _j("exceptions"),
        sa.Column("limits", sa.Text(), nullable=True),
        _j("structured", "{}"),
        sa.Column("comparison", sa.String(15), nullable=False, server_default="insufficient"),
        sa.Column("comparison_note", sa.Text(), nullable=True),
        sa.Column("interview_question_ref", sa.JSON(), nullable=True),
        _j("theme_keys"),
        _j("evidence_ids"),
        sa.Column("status", sa.String(12), nullable=False, server_default="planned"),
    )
    op.create_table(
        "kn_procedure",
        *_row(),
        _eng(),
        sa.Column("title", sa.String(300), nullable=False),
        sa.Column("code", sa.String(60), nullable=True),
        sa.Column("cycle_key", sa.String(40), nullable=True),
        sa.Column("process_id", sa.String(32), nullable=True),
        sa.Column("service", sa.String(200), nullable=True),
        sa.Column("owner_id", sa.String(32), nullable=True),
        sa.Column("objective", sa.Text(), nullable=True),
        sa.Column("version", sa.String(40), nullable=True),
        sa.Column("established_on", sa.Date(), nullable=True),
        sa.Column("updated_on", sa.Date(), nullable=True),
        sa.Column("effective_on", sa.Date(), nullable=True),
        sa.Column("manual_ref", sa.String(200), nullable=True),
        _j("actor_ids"),
        sa.Column("status", sa.String(12), nullable=False, server_default="unknown"),
        _j("steps"),
        _j("rules"),
        _j("matrix"),
        _j("history"),
        _j("evidence_ids"),
        _j("theme_keys"),
    )
    op.create_index("ix_kn_proc_cycle", "kn_procedure", ["engagement_id", "cycle_key"])
    op.create_table(
        "kn_process",
        *_row(),
        _eng(),
        sa.Column("title", sa.String(300), nullable=False),
        sa.Column("cycle_key", sa.String(40), nullable=True),
        sa.Column("objective", sa.Text(), nullable=True),
        sa.Column("owner_id", sa.String(32), nullable=True),
        sa.Column("scope", sa.Text(), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("status", sa.String(12), nullable=False, server_default="draft"),
        sa.Column("template_key", sa.String(40), nullable=True),
        _j("lanes"),
        _j("nodes"),
        _j("edges"),
        sa.Column("validated_by", sa.String(100), nullable=True),
        sa.Column("validated_at", sa.DateTime(timezone=True), nullable=True),
        _j("history"),
    )
    op.create_table(
        "kn_item",
        *_row(),
        _eng(),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("title", sa.String(300), nullable=False),
        sa.Column("detail", sa.Text(), nullable=True),
        sa.Column("status", sa.String(12), nullable=False, server_default="open"),
        sa.Column("cycle_key", sa.String(40), nullable=True),
        _j("theme_keys"),
        _j("sources"),
        sa.Column("resolution", sa.Text(), nullable=True),
        sa.Column("for_step3", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("risk_id", sa.String(32), nullable=True),
    )


def downgrade() -> None:
    for t in (
        "kn_item",
        "kn_process",
        "kn_procedure",
        "kn_observation",
        "kn_interview",
        "kn_evidence",
        "kn_actor",
        "kn_sheet",
    ):
        op.drop_table(t)
