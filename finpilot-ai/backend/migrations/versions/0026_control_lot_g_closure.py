"""etape III LOT G : versions de preuves, validation par cycle, appreciation globale, instantanes de cloture

Migration ADDITIVE : quatre nouvelles tables ; aucune table existante n'est modifiee (migrations 0020 a 0025 inchangees).

Revision ID: 0026
Revises: 0025
"""

import sqlalchemy as sa
from alembic import op

revision = "0026"
down_revision = "0025"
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


def _i(name: str, default: str = "1") -> sa.Column:
    return sa.Column(name, sa.Integer(), nullable=False, server_default=default)


def upgrade() -> None:
    op.create_table(
        "ic_evidence_version", *_row(),
        _s("evidence_id", 32, False), _i("seq"), _s("business_fp", 40, False), _s("admin_fp", 40, False), _s("doc_sha", 64), _s("kind", 14, False),
        sa.Column("detected_at", sa.DateTime(timezone=True), nullable=False), _t("note"),
    )  # fmt: skip
    op.create_index("ix_ic_evidence_version_evidence_id", "ic_evidence_version", ["evidence_id"])
    op.create_table(
        "ic_cycle_validation", *_row(),
        _s("cycle_key", 40, False), _s("state", 10, False, "draft"), _i("version"), _s("prepared_by", 100), _s("reviewer", 100), _t("review_note"), _j("reserves"),
        _s("validated_fp", 40), _j("validated_snapshot", "{}"), _j("history"),
    )  # fmt: skip
    op.create_table(
        "ic_global_appraisal", *_row(),
        _j("content", "{}"), _i("version"), _s("review_state", 10, False, "draft"), _s("review_by", 100), _j("history"),
    )  # fmt: skip
    op.create_table(
        "ic_closure", *_row(),
        _i("seq"), _s("kind", 10, False), _j("snapshot", "{}"), _s("snapshot_hash", 40), _j("cycles"), _t("reason"), _s("author", 100, False, ""),
    )  # fmt: skip


def downgrade() -> None:
    for t in ("ic_closure", "ic_global_appraisal", "ic_cycle_validation", "ic_evidence_version"):
        op.drop_table(t)
