"""dossiers, versions de donnees et analyses enregistrees (ajouts non destructifs)

Revision ID: 0003
Revises: 0002
"""
import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Dossier = organisation enrichie
    op.add_column("organization", sa.Column("company_name", sa.String(length=200), nullable=True))
    op.add_column("organization", sa.Column("status", sa.String(length=20), nullable=False,
                                            server_default="active"))
    op.add_column("organization", sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True))
    # Semantique de versionnement des imports (les lignes ne sont jamais supprimees)
    op.add_column("import_batch", sa.Column("mode", sa.String(length=20), nullable=False,
                                            server_default="add"))
    op.add_column("import_batch", sa.Column("replaces_batch_id", sa.String(length=32), nullable=True))
    op.add_column("import_batch", sa.Column("superseded_by_batch_id", sa.String(length=32), nullable=True))
    op.add_column("import_batch", sa.Column("change_note", sa.Text(), nullable=True))
    op.add_column("import_batch", sa.Column("periods", sa.JSON(), nullable=True))
    op.add_column("import_batch", sa.Column("row_count", sa.Integer(), nullable=True))
    op.add_column("import_batch", sa.Column("import_options", sa.JSON(), nullable=True))
    op.add_column("import_batch", sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("analysis_report", sa.Column("data_version_id", sa.String(length=32), nullable=True))

    op.create_table(
        "data_version",
        sa.Column("id", sa.String(length=32), primary_key=True),
        sa.Column("organization_id", sa.String(length=32), sa.ForeignKey("organization.id"), nullable=False),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("fingerprint", sa.String(length=64), nullable=False),
        sa.Column("rules_version", sa.String(length=40), nullable=False),
        sa.Column("chart_of_accounts", sa.String(length=50), nullable=True),
        sa.Column("parent_version_id", sa.String(length=32), nullable=True),
        sa.Column("action", sa.String(length=40), nullable=False),
        sa.Column("change", sa.JSON(), nullable=False),
        sa.Column("batches", sa.JSON(), nullable=False),
        sa.Column("periods", sa.JSON(), nullable=False),
        sa.Column("currencies", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_data_version_organization_id", "data_version", ["organization_id"])
    op.create_index("uq_version_org_number", "data_version", ["organization_id", "number"], unique=True)

    op.create_table(
        "analysis_run",
        sa.Column("id", sa.String(length=32), primary_key=True),
        sa.Column("organization_id", sa.String(length=32), sa.ForeignKey("organization.id"), nullable=False),
        sa.Column("data_version_id", sa.String(length=32), sa.ForeignKey("data_version.id"), nullable=False),
        sa.Column("kind", sa.String(length=30), nullable=False),
        sa.Column("title", sa.String(length=300), nullable=False),
        sa.Column("params", sa.JSON(), nullable=False),
        sa.Column("result", sa.JSON(), nullable=False),
        sa.Column("engine_version", sa.String(length=40), nullable=False),
        sa.Column("previous_run_id", sa.String(length=32), nullable=True),
        sa.Column("conversation_id", sa.String(length=32), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_analysis_run_organization_id", "analysis_run", ["organization_id"])
    op.create_index("ix_analysis_run_data_version_id", "analysis_run", ["data_version_id"])
    op.create_index("ix_analysis_run_created_at", "analysis_run", ["created_at"])


def downgrade() -> None:
    op.drop_table("analysis_run")
    op.drop_table("data_version")
    for col in ("data_version_id",):
        op.drop_column("analysis_report", col)
    for col in ("deleted_at", "import_options", "row_count", "periods", "change_note",
                "superseded_by_batch_id", "replaces_batch_id", "mode"):
        op.drop_column("import_batch", col)
    for col in ("updated_at", "status", "company_name"):
        op.drop_column("organization", col)
