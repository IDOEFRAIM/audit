"""etape III LOT D : separation des taches, regles d'autorisation, delegations, decisions sur le risque lie au controle

Migration ADDITIVE : cinq nouvelles tables et quelques colonnes nullables / a valeur par defaut ajoutees a `ic_assessment` et
`ic_risk_proposal` (migration 0022 non modifiee). Aucune donnee existante n'est reecrite.

Revision ID: 0023
Revises: 0022
"""

import sqlalchemy as sa
from alembic import op

revision = "0023"
down_revision = "0022"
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


def _s(name: str, n: int, nullable: bool = True, default: str | None = None) -> sa.Column:
    return sa.Column(name, sa.String(n), nullable=nullable, server_default=default)


def _t(name: str) -> sa.Column:
    return sa.Column(name, sa.Text(), nullable=True)


def _b(name: str, default: str = "0") -> sa.Column:
    return sa.Column(name, sa.Boolean(), nullable=False, server_default=default)


def _i(name: str, default: str | None = None, nullable: bool = False) -> sa.Column:
    return sa.Column(name, sa.Integer(), nullable=nullable, server_default=default)


def _d(name: str) -> sa.Column:
    return sa.Column(name, sa.Date(), nullable=True)


def _dt(name: str) -> sa.Column:
    return sa.Column(name, sa.DateTime(timezone=True), nullable=True)


def upgrade() -> None:
    op.create_table(
        "ic_sod_rule", *_row(),
        _s("key", 40, False), _s("title", 300, False), _t("description"), _s("nature_a", 20, False), _s("nature_b", 20, False), _s("domain", 80),
        _j("cycle_keys"), _j("process_ids"), _s("scope_mode", 14, False, "process"), _t("conditions"), _t("exceptions"), _j("risk_ids"), _j("objective_ids"),
        _j("compensating_hints"), _s("origin", 12, False, "proposed"), _s("library_version", 20), _i("version", "1"), _s("state", 10, False, "inactive"),
        _t("decision_note"), _s("decided_by", 100), _dt("decided_at"), _j("history"),
    )  # fmt: skip
    op.create_table(
        "ic_sod_candidate", *_row(),
        _s("fingerprint", 40, False), _s("input_hash", 40, False), _s("rule_id", 32, False), _s("rule_key", 40, False), _i("rule_version", "1"),
        _s("subject_id", 32, False), _s("subject_kind", 10, False, "person"), _s("process_id", 32), _s("cycle_key", 40), _s("scope_kind", 14, False, "process"),
        _t("scope_label"), _j("resp_a"), _j("resp_b"), _j("activities"), _j("overlap", "{}"), _j("bases", "{}"), _j("sources"), _j("evidence_ids"), _j("risk_ids"),
        _j("missing"), _t("limits"), _t("explanation"), _s("state", 16, False, "to_examine"), _t("expected_situation"), _t("identified_situation"),
        _t("corroboration"), _t("explanations"), _t("contradictions"), _t("it_rights"), _t("info_needed"), _j("compensating"), _j("test_ids"), _t("decision_note"),
        _s("decided_by", 100), _dt("decided_at"), _s("decided_on_hash", 40), _s("review_state", 10, False, "draft"), _s("review_by", 100), _t("review_note"),
        _j("stale", "{}"), _b("lot_f_flag"), _t("lot_f_note"), _s("issue_key", 60), _i("version", "1"), _j("history"),
    )  # fmt: skip
    op.create_index("ix_ic_sod_candidate_rule_id", "ic_sod_candidate", ["rule_id"])
    op.create_index("ix_ic_sod_cand_fp", "ic_sod_candidate", ["engagement_id", "fingerprint"])
    op.create_table(
        "ic_auth_rule", *_row(),
        _s("key", 40, False), _s("title", 300, False), _s("operation", 120), _s("process_id", 32), _j("cycle_keys"), _s("org_scope", 200), _j("authorities"),
        _s("validation_mode", 12, False, "simple"), _b("prior_required"), _t("min_amount"), _t("max_amount"), _b("min_inclusive", "1"), _b("max_inclusive", "1"),
        _s("currency", 3), _d("valid_from"), _d("valid_to"), _j("conditions"), _t("unresolved_conditions"), _t("exceptions"), _j("expected_documents"),
        _s("validation_means", 200), _s("basis", 10, False, "formal"), _j("evidence_ids"), _s("procedure_id", 32), _i("rule_index", None, True), _t("source_text"),
        _j("source_snapshot", "{}"), _s("source_fingerprint", 40), _s("procedure_version", 40), _s("state", 10, False, "draft"), _j("conflicts"), _s("structured_by", 100),
        _t("structured_note"), _s("review_state", 10, False, "draft"), _s("review_by", 100), _i("version", "1"), _j("history"),
    )  # fmt: skip
    op.create_table(
        "ic_auth_delegation", *_row(),
        _s("from_actor_id", 32), _s("to_actor_id", 32), _s("power", 300), _s("nature", 20), _t("scope"), _j("operations"), _j("process_ids"), _t("max_amount"),
        _s("currency", 3), _d("valid_from"), _d("valid_to"), _t("conditions"), _t("restrictions"), _s("subdelegation", 8, False, "unknown"),
        _s("replaces_holder", 8, False, "unknown"), _t("source"), _j("evidence_ids"), _s("basis", 10, False, "declared"), _s("source_actor_id", 32),
        _i("source_index", None, True), _s("source_fingerprint", 40), _s("state", 10, False, "draft"), _i("version", "1"), _j("history"),
    )  # fmt: skip
    op.create_table(
        "ic_risk_basis", *_row(),
        _s("risk_id", 32, False), _s("decision", 14, False), sa.Column("justification", sa.Text(), nullable=False), _j("assessment_ids"), _j("test_ids"),
        _j("proposal_ids"), _t("limits"), _s("review_state", 10, False, "draft"), _s("review_by", 100), _t("review_note"), _s("state", 10, False, "current"), _j("history"),
    )  # fmt: skip
    op.create_index("ix_ic_risk_basis_risk_id", "ic_risk_basis", ["risk_id"])
    # colonnes additives des tables du LOT C
    op.add_column("ic_assessment", _j("ext", "{}"))
    op.add_column("ic_risk_proposal", _t("decision_note"))
    op.add_column("ic_risk_proposal", _s("retained_level", 15))
    op.add_column("ic_risk_proposal", _s("decided_by", 100))
    op.add_column("ic_risk_proposal", _dt("decided_at"))


def downgrade() -> None:
    with op.batch_alter_table("ic_risk_proposal") as b:
        for c in ("decided_at", "decided_by", "retained_level", "decision_note"):
            b.drop_column(c)
    with op.batch_alter_table("ic_assessment") as b:
        b.drop_column("ext")
    for t in ("ic_risk_basis", "ic_auth_delegation", "ic_auth_rule", "ic_sod_candidate", "ic_sod_rule"):
        op.drop_table(t)
