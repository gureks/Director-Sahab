"""Add avatar_url to creators and raw_markdown to style_skills.

Revision ID: 0004_avatar_and_skill_markdown
Revises: 0003_creator_persona_profile
Create Date: 2026-12-11
"""

from alembic import op
import sqlalchemy as sa

revision = "0004_avatar_and_skill_markdown"
down_revision = "0003_creator_persona_profile"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("creators", sa.Column("avatar_url", sa.Text(), nullable=True))
    op.add_column("style_skills", sa.Column("raw_markdown", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("style_skills", "raw_markdown")
    op.drop_column("creators", "avatar_url")
