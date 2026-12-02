"""planification de mission : dossier, cycles, objectifs, risques, taches, equipe, propositions, versions

Revision ID: 0014
Revises: 0013
"""

import sqlalchemy as sa
from alembic import op

revision = "0014"
down_revision = "0013"
branch_labels = None
depends_on = None

TABLES = [
    "plan_event",
    "plan_version",
    "plan_proposal",
    "plan_task",
    "plan_member",
    "plan_auditor",
    "plan_risk",
    "plan_objective",
    "plan_document",
    "plan_cycle",
    "plan_header",
]


def _id() -> sa.Column:  # type: ignore[type-arg]
    return sa.Column("id", sa.String(32), primary_key=True)


def _eng() -> sa.Column:  # type: ignore[type-arg]
    return sa.Column(
        "engagement_id", sa.String(32), sa.ForeignKey("audit_engagement.id"), nullable=False, index=True
    )


def _dt(name: str, nullable: bool = True) -> sa.Column:  # type: ignore[type-arg]
    return sa.Column(name, sa.DateTime(timezone=True), nullable=nullable)


def _s(name: str, n: int = 100, nullable: bool = True) -> sa.Column:  # type: ignore[type-arg]
    return sa.Column(name, sa.String(n), nullable=nullable)


def _t(name: str) -> sa.Column:  # type: ignore[type-arg]
    return sa.Column(name, sa.Text(), nullable=True)


def _j(name: str) -> sa.Column:  # type: ignore[type-arg]
    return sa.Column(name, sa.JSON(), nullable=True)


def _d(name: str) -> sa.Column:  # type: ignore[type-arg]
    return sa.Column(name, sa.Date(), nullable=True)


def _b(name: str, default: bool) -> sa.Column:  # type: ignore[type-arg]
    return sa.Column(name, sa.Boolean(), nullable=False, server_default=sa.true() if default else sa.false())


def _i(name: str) -> sa.Column:  # type: ignore[type-arg]
    return sa.Column(name, sa.Integer(), nullable=False, server_default="0")


def upgrade() -> None:
    op.create_table(
        "plan_header",
        sa.Column("engagement_id", sa.String(32), sa.ForeignKey("audit_engagement.id"), primary_key=True),
        sa.Column(
            "organization_id", sa.String(32), sa.ForeignKey("organization.id"), nullable=False, index=True
        ),
        _s("reference", 60),
        _s("engagement_type", 20, False),
        _s("responsible"),
        _t("general_objective"),
        _d("deadline"),
        _j("entity"),
        _j("settings"),
        _s("status", 20, False),
        _i("version_number"),
        _s("analysis_data_version_id", 32),
        _dt("created_at", False),
        _dt("updated_at", False),
    )
    op.create_table(
        "plan_cycle",
        _id(),
        _eng(),
        _s("key", 40, False),
        _s("label", 120, False),
        _t("description"),
        _j("prefixes"),
        _s("status", 15, False),
        _t("justification"),
        _t("comment"),
        _j("entities"),
        _t("particularities"),
        _s("origin", 10, False),
        _s("decided_by"),
        _s("exclusion_validated_by"),
        _dt("exclusion_validated_at"),
        _dt("updated_at", False),
    )
    op.create_index("uq_plan_cycle_key", "plan_cycle", ["engagement_id", "key"], unique=True)
    op.create_table(
        "plan_document",
        _id(),
        _eng(),
        _s("kind", 30, False),
        _s("name", 255, False),
        _d("doc_date"),
        _s("fiscal_year", 20),
        _s("source", 200),
        _s("version", 40),
        _s("reference"),
        _s("batch_id", 32),
        _s("document_id", 32),
        _s("created_by", 100, False),
        _dt("created_at", False),
        _dt("removed_at"),
    )
    op.create_table(
        "plan_objective",
        _id(),
        _eng(),
        _s("cycle_key", 40),
        _s("title", 300, False),
        _t("description"),
        _j("assertions"),
        _t("justification"),
        _s("priority", 10, False),
        _s("origin", 10, False),
        _s("template_key", 60),
        _s("status", 12, False),
        _t("comment"),
        _s("decided_by"),
        _dt("decided_at"),
        _s("created_by", 100, False),
        _dt("created_at", False),
        _dt("updated_at", False),
    )
    op.create_table(
        "plan_risk",
        _id(),
        _eng(),
        _s("cycle_key", 40),
        _s("title", 300, False),
        _t("description"),
        _s("category", 30, False),
        _j("accounts"),
        _j("assertions"),
        _j("objective_ids"),
        _j("factors"),
        _s("origin", 20, False),
        _s("signal_key", 80),
        _j("evidence"),
        _t("fact"),
        _t("hypothesis"),
        _s("inherent_level", 15, False),
        _s("control_level", 15, False),
        _s("detection_level", 15, False),
        _t("rationale"),
        _j("missing_info"),
        _s("status", 12, False),
        _b("significant", False),
        _t("significant_justification"),
        _t("response"),
        _s("assessed_by"),
        _s("decided_by"),
        _dt("decided_at"),
        _s("data_version_id", 32),
        _s("created_by", 100, False),
        _dt("created_at", False),
        _dt("updated_at", False),
    )
    op.create_table(
        "plan_auditor",
        _id(),
        _s("name", 150, False),
        _s("function"),
        _s("experience", 15, False),
        _j("skills"),
        _j("specialisations"),
        _t("hours_per_day"),
        _j("weekdays"),
        _j("unavailability"),
        _j("conflicts"),
        _t("comment"),
        _b("active", True),
        _dt("created_at", False),
    )
    op.create_table(
        "plan_member",
        _id(),
        _eng(),
        sa.Column("auditor_id", sa.String(32), sa.ForeignKey("plan_auditor.id"), nullable=False),
        _s("role", 30, False),
        _j("cycle_keys"),
        _s("independence_declared_by"),
        _dt("independence_declared_at"),
        _t("independence_note"),
        _dt("removed_at"),
        _dt("created_at", False),
    )
    op.create_index("uq_plan_member", "plan_member", ["engagement_id", "auditor_id"], unique=True)
    op.create_table(
        "plan_task",
        _id(),
        _eng(),
        _s("title", 300, False),
        _t("description"),
        _s("step", 20, False),
        _s("work_type", 30, False),
        _j("cycle_keys"),
        _j("objective_ids"),
        _j("risk_ids"),
        _s("deliverable", 300),
        _d("start_date"),
        _d("end_date"),
        _t("hours"),
        _s("hours_basis", 15, False),
        _s("priority", 10, False),
        _s("owner_id", 32),
        _j("contributor_ids"),
        _s("reviewer_id", 32),
        _b("review_required", True),
        _j("depends_on"),
        _j("required_skills"),
        _j("documents"),
        _s("status", 15, False),
        _s("origin", 10, False),
        _s("template_key", 80),
        _t("comment"),
        _s("created_by", 100, False),
        _dt("created_at", False),
        _dt("updated_at", False),
    )
    op.create_table(
        "plan_proposal",
        _id(),
        _eng(),
        _s("kind", 20, False),
        _s("title", 300, False),
        _j("payload"),
        _j("sources"),
        _t("rationale"),
        _j("assumptions"),
        _s("origin", 20, False),
        _s("status", 20, False),
        _s("data_version_id", 32),
        _i("plan_version"),
        _s("decided_by"),
        _dt("decided_at"),
        _t("decision_note"),
        _dt("created_at", False),
    )
    op.create_table(
        "plan_version",
        _id(),
        _eng(),
        sa.Column("number", sa.Integer(), nullable=False),
        _j("snapshot"),
        _s("data_version_id", 32),
        _s("validated_by", 100, False),
        _t("note"),
        _dt("created_at", False),
    )
    op.create_index("uq_plan_version", "plan_version", ["engagement_id", "number"], unique=True)
    op.create_table(
        "plan_event",
        _id(),
        _eng(),
        _s("entity", 30, False),
        _s("entity_id", 40),
        _s("action", 30, False),
        _j("old"),
        _j("new"),
        _s("origin", 20, False),
        _s("author", 100, False),
        _t("justification"),
        _i("plan_version"),
        _j("impacted"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, index=True),
    )


def downgrade() -> None:
    for t in TABLES:
        op.drop_table(t)
