"""Add trend_items and outlier_analyses tables for Phase 2 analytics dashboards."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0002_trend_and_outlier_tables"
down_revision = "0001_initial_schema"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "trend_items",
        sa.Column("id", sa.Uuid(), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("workspace_id", sa.Uuid(), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        sa.Column("connector_id", sa.Uuid(), sa.ForeignKey("feed_connectors.id", ondelete="CASCADE"), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("url", sa.Text(), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("summary", sa.Text(), server_default=sa.text("''"), nullable=False),
        sa.Column("score", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("status", sa.Text(), server_default=sa.text("'shortlisted'"), nullable=False),
        sa.Column("drop_reason", sa.Text(), nullable=True),
        sa.Column("metrics", postgresql.JSONB(), server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("status IN ('shortlisted', 'dropped', 'promoted')", name="ck_trend_items_status"),
    )
    op.create_index("ix_trend_items_workspace_id", "trend_items", ["workspace_id"])
    op.create_index("ix_trend_items_connector_id", "trend_items", ["connector_id"])

    op.create_table(
        "outlier_analyses",
        sa.Column("id", sa.Uuid(), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("workspace_id", sa.Uuid(), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        sa.Column("creator_profile_url", sa.Text(), nullable=False),
        sa.Column("creator_handle", sa.Text(), nullable=False),
        sa.Column("sample_size", sa.Integer(), server_default=sa.text("20"), nullable=False),
        sa.Column("median_views", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("threshold_views", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("videos", postgresql.JSONB(), server_default=sa.text("'[]'::jsonb"), nullable=False),
        sa.Column("shortlisted_count", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("dropped_count", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
    )
    op.create_index("ix_outlier_analyses_workspace_id", "outlier_analyses", ["workspace_id"])

    for table in ("trend_items", "outlier_analyses"):
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY;")
        op.execute(
            f"""
            CREATE POLICY {table}_workspace_isolation ON {table}
            USING (
                current_setting('app.current_workspace_id', true) IS NULL
                OR workspace_id::text = current_setting('app.current_workspace_id', true)
            );
            """
        )


def downgrade() -> None:
    op.drop_table("outlier_analyses")
    op.drop_table("trend_items")
