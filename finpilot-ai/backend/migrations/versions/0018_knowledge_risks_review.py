"""etape II : liens risques / processus et revue du dossier de prise de connaissance (schema additif)

Revision ID: 0018
Revises: 0017
"""

import sqlalchemy as sa
from alembic import op

revision = "0018"
down_revision = "0017"
branch_labels = None
depends_on = None


def _j(name: str, default: str = "[]") -> sa.Column:
    return sa.Column(name, sa.JSON(), nullable=False, server_default=default)


def upgrade() -> None:
    op.create_table(
        "kn_risk_link",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("created_by", sa.String(100), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("removed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "engagement_id", sa.String(32), sa.ForeignKey("audit_engagement.id"), nullable=False, index=True
        ),
        sa.Column("risk_id", sa.String(32), nullable=False, index=True),
        _j("process_ids"),
        _j("node_refs"),
        _j("sources"),
        _j("theme_keys"),
        _j("controls"),
        sa.Column("causes", sa.Text(), nullable=True),
        sa.Column("consequences", sa.Text(), nullable=True),
        sa.Column("likelihood_note", sa.Text(), nullable=True),
        sa.Column("impact_note", sa.Text(), nullable=True),
        _j("follow_up"),
        _j("reconciliations"),
    )
    op.create_table(
        "kn_dossier",
        sa.Column("engagement_id", sa.String(32), sa.ForeignKey("audit_engagement.id"), primary_key=True),
        sa.Column("status", sa.String(12), nullable=False, server_default="draft"),
        sa.Column("version", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("prepared_by", sa.String(100), nullable=True),
        sa.Column("reviewer", sa.String(100), nullable=True),
        sa.Column("validated_by", sa.String(100), nullable=True),
        sa.Column("validated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("decision", sa.Text(), nullable=True),
        _j("fingerprints", "{}"),
        _j("history"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("kn_dossier")
    op.drop_table("kn_risk_link")
