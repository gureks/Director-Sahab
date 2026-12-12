"""Add LLM traceability fields to token_usage_logs and status to outlier_analyses.

Revision ID: 0005_llm_traceability_and_outlier_status
Revises: 0004_avatar_and_skill_markdown
Create Date: 2026-12-13
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0005_llm_trace_outlier_status"
down_revision = "0004_avatar_and_skill_markdown"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "token_usage_logs",
        sa.Column(
            "creator_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("creators.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.add_column("token_usage_logs", sa.Column("prompt_text", sa.Text(), nullable=True))
    op.add_column("token_usage_logs", sa.Column("output_text", sa.Text(), nullable=True))
    op.add_column(
        "outlier_analyses",
        sa.Column("status", sa.Text(), nullable=False, server_default="done"),
    )
    op.add_column("outlier_analyses", sa.Column("error_message", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("outlier_analyses", "error_message")
    op.drop_column("outlier_analyses", "status")
    op.drop_column("token_usage_logs", "output_text")
    op.drop_column("token_usage_logs", "prompt_text")
    op.drop_column("token_usage_logs", "creator_id")
