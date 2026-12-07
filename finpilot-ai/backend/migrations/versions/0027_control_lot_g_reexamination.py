"""etape III LOT G (correctifs) : versions de preuves fixees par les travaux, reexamens explicites, revue de matrice, adoption du registre

Migration ADDITIVE : quatre nouvelles tables et une colonne nullable (`ic_evidence_version.fields`) ; les colonnes d'empreintes sont elargies
a 64 caracteres (SHA-256 ; les anciennes empreintes SHA-1 de 40 caracteres restent valides et verifiees). Migrations 0020 a 0026 inchangees.
Retour arriere : les tables sont supprimees ; les colonnes ne sont pas retrecies (des empreintes SHA-256 pourraient etre tronquees).

Revision ID: 0027
Revises: 0026
"""

import sqlalchemy as sa
from alembic import op

revision = "0027"
down_revision = "0026"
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


def _t(name: str, nullable: bool = True) -> sa.Column:
    return sa.Column(name, sa.Text(), nullable=nullable, server_default=None if nullable else "")


def upgrade() -> None:
    with op.batch_alter_table("ic_evidence_version") as b:
        b.alter_column("business_fp", existing_type=sa.String(40), type_=sa.String(64), existing_nullable=False)
        b.alter_column("admin_fp", existing_type=sa.String(40), type_=sa.String(64), existing_nullable=False)
        b.add_column(sa.Column("fields", sa.JSON(), nullable=True))
    with op.batch_alter_table("ic_cycle_validation") as b:
        b.alter_column("validated_fp", existing_type=sa.String(40), type_=sa.String(64), existing_nullable=True)
    with op.batch_alter_table("ic_closure") as b:
        b.alter_column("snapshot_hash", existing_type=sa.String(40), type_=sa.String(64), existing_nullable=True)
    op.create_table(
        "ic_evidence_pin", *_row(),
        _s("holder_kind", 40, False), _s("holder_id", 32, False), _s("evidence_id", 32, False), _s("fp", 64, False), _s("doc_sha", 64),
        sa.Column("seq", sa.Integer(), nullable=True), sa.Column("fields", sa.JSON(), nullable=True), _s("basis", 12, False, "cited"),
        sa.Column("pinned_at", sa.DateTime(timezone=True), nullable=False),
    )  # fmt: skip
    op.create_index("ix_ic_evidence_pin_holder_id", "ic_evidence_pin", ["holder_id"])
    op.create_index("ix_ic_evidence_pin_evidence_id", "ic_evidence_pin", ["evidence_id"])
    op.create_table(
        "ic_evidence_review", *_row(),
        _s("holder_kind", 40, False), _s("holder_id", 32, False), _s("evidence_id", 32, False), _s("from_fp", 64, False), _s("to_fp", 64, False),
        sa.Column("from_seq", sa.Integer(), nullable=True), sa.Column("to_seq", sa.Integer(), nullable=True), _s("state_at_review", 14, False, "modified"),
        _j("differences"), _j("impacted", "{}"), _t("impact_text", False), _s("decision", 20, False), _t("justification", False),
        sa.Column("needs_review", sa.Boolean(), nullable=False, server_default=sa.false()), _s("author", 100, False, ""),
    )  # fmt: skip
    op.create_index("ix_ic_evidence_review_holder_id", "ic_evidence_review", ["holder_id"])
    op.create_index("ix_ic_evidence_review_evidence_id", "ic_evidence_review", ["evidence_id"])
    op.create_table("ic_matrix_review", *_row(), _s("fp", 64, False), _t("note", False), _s("reviewer", 100, False, ""))
    op.create_table(
        "ic_registry_adoption", *_row(),
        _t("reason", False), _s("adopted_by", 100, False, ""), _j("legacy_snapshot"), _s("legacy_hash", 64, False, ""),
    )  # fmt: skip


def downgrade() -> None:
    for t in ("ic_registry_adoption", "ic_matrix_review", "ic_evidence_review", "ic_evidence_pin"):
        op.drop_table(t)
    with op.batch_alter_table("ic_evidence_version") as b:
        b.drop_column("fields")
