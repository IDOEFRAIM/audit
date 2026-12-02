"""couverture des objectifs : decision documentee (non applicable / provisoire)

Revision ID: 0015
Revises: 0014
"""
import sqlalchemy as sa
from alembic import op

revision = "0015"
down_revision = "0014"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("plan_objective") as b:
        b.add_column(sa.Column("coverage_status", sa.String(15), nullable=False, server_default="auto"))
        b.add_column(sa.Column("coverage_note", sa.Text(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("plan_objective") as b:
        b.drop_column("coverage_note")
        b.drop_column("coverage_status")
