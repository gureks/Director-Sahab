"""Add persona_profile JSONB column to creators (BL-005).

Revision ID: 0003_creator_persona_profile
Revises: 0002_trend_and_outlier_tables
Create Date: 2026-12-10
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0003_creator_persona_profile"
down_revision = "0002_trend_and_outlier_tables"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "creators",
        sa.Column(
            "persona_profile",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
    )


def downgrade() -> None:
    op.drop_column("creators", "persona_profile")
