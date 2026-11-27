"""ai_conversation.state : memoire structuree minimale (ajout non destructif)

Revision ID: 0002
Revises: 0001
"""
import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("ai_conversation", sa.Column("state", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("ai_conversation", "state")
