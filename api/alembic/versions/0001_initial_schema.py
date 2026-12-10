"""Initial schema for Director Sahab Studio (13 tables + RLS-ready policies)."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0001_initial_schema"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "workspaces",
        sa.Column("id", sa.Uuid(), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
    )

    op.create_table(
        "users",
        sa.Column("id", sa.Uuid(), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("email", sa.Text(), unique=True, nullable=False),
        sa.Column("password_hash", sa.Text(), nullable=False),
        sa.Column("full_name", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
    )

    op.create_table(
        "workspace_members",
        sa.Column("workspace_id", sa.Uuid(), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("role", sa.Text(), nullable=False),
        sa.CheckConstraint("role IN ('owner', 'director', 'editor', 'viewer')", name="ck_workspace_members_role"),
    )

    op.create_table(
        "creators",
        sa.Column("id", sa.Uuid(), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("workspace_id", sa.Uuid(), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        sa.Column("handle", sa.Text(), nullable=False),
        sa.Column("display_name", sa.Text(), nullable=False),
        sa.Column("brand_voice_prompt", sa.Text(), nullable=False),
        sa.Column("phonetic_dictionary", postgresql.JSONB(), server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.Column("default_speech_rate", sa.Numeric(3, 2), server_default=sa.text("1.15"), nullable=False),
        sa.Column("voicestudio_voice_id", sa.Text(), nullable=False),
        sa.Column("heygen_look_pool", postgresql.JSONB(), server_default=sa.text("'[]'::jsonb"), nullable=False),
        sa.Column("last_used_look", sa.Text(), nullable=True),
        sa.Column("platform_cta_configs", postgresql.JSONB(), server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.Column("proxy_config", postgresql.JSONB(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
    )
    op.create_index("ix_creators_workspace_id", "creators", ["workspace_id"])

    op.create_table(
        "feed_connectors",
        sa.Column("id", sa.Uuid(), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("workspace_id", sa.Uuid(), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("connector_type", sa.Text(), nullable=False),
        sa.Column("endpoint_url", sa.Text(), nullable=False),
        sa.Column("config", postgresql.JSONB(), server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("poll_interval_mins", sa.Integer(), server_default=sa.text("60"), nullable=False),
        sa.Column("last_polled_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "connector_type IN ('rss', 'google_trends', 'github_trending', 'hacker_news', 'reddit', 'webhook')",
            name="ck_feed_connectors_type",
        ),
    )
    op.create_index("ix_feed_connectors_workspace_id", "feed_connectors", ["workspace_id"])

    op.create_table(
        "style_skills",
        sa.Column("id", sa.Uuid(), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("workspace_id", sa.Uuid(), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("origin_type", sa.Text(), nullable=False),
        sa.Column("source_url", sa.Text(), nullable=True),
        sa.Column("style_spec", postgresql.JSONB(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "origin_type IN ('imported_skill', 'extracted_video', 'builtin')",
            name="ck_style_skills_origin_type",
        ),
    )
    op.create_index("ix_style_skills_workspace_id", "style_skills", ["workspace_id"])

    op.create_table(
        "topic_seeds",
        sa.Column("id", sa.Uuid(), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("workspace_id", sa.Uuid(), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        sa.Column("source_type", sa.Text(), nullable=False),
        sa.Column("source_url", sa.Text(), nullable=True),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("extracted_facts", postgresql.JSONB(), server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.Column("delta_proof", postgresql.JSONB(), server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.Column("shared_media_assets", postgresql.JSONB(), server_default=sa.text("'[]'::jsonb"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "source_type IN ('trend_radar', 'creator_audit', 'direct_remix')",
            name="ck_topic_seeds_source_type",
        ),
    )
    op.create_index("ix_topic_seeds_workspace_id", "topic_seeds", ["workspace_id"])

    op.create_table(
        "production_jobs",
        sa.Column("id", sa.Uuid(), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("workspace_id", sa.Uuid(), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        sa.Column("topic_seed_id", sa.Uuid(), sa.ForeignKey("topic_seeds.id", ondelete="CASCADE"), nullable=False),
        sa.Column("creator_id", sa.Uuid(), sa.ForeignKey("creators.id", ondelete="CASCADE"), nullable=False),
        sa.Column("stage", sa.Text(), server_default=sa.text("'IDEA_INBOX'"), nullable=False),
        sa.Column("active_revision", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column("selected_hook_index", sa.Integer(), nullable=True),
        sa.Column("ordered_style_skill_ids", postgresql.ARRAY(sa.Uuid()), server_default=sa.text("'{}'"), nullable=False),
        sa.Column("speech_rate_override", sa.Numeric(3, 2), nullable=True),
        sa.Column("chosen_avatar_look", sa.Text(), nullable=True),
        sa.Column("artifacts", postgresql.JSONB(), server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("selected_hook_index IN (1, 2, 3)", name="ck_production_jobs_hook_idx"),
    )
    op.create_index("ix_production_jobs_workspace_id", "production_jobs", ["workspace_id"])

    op.create_table(
        "script_revisions",
        sa.Column("id", sa.Uuid(), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("job_id", sa.Uuid(), sa.ForeignKey("production_jobs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("revision_number", sa.Integer(), nullable=False),
        sa.Column("hooks", postgresql.JSONB(), nullable=False),
        sa.Column("body_display_text", sa.Text(), nullable=False),
        sa.Column("body_phonetic_text", sa.Text(), nullable=False),
        sa.Column("master_audio_key", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.UniqueConstraint("job_id", "revision_number", name="uq_script_revisions_job_rev"),
    )

    op.create_table(
        "timeline_segments",
        sa.Column("id", sa.Uuid(), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("job_id", sa.Uuid(), sa.ForeignKey("production_jobs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("revision_number", sa.Integer(), nullable=False),
        sa.Column("line_index", sa.Integer(), nullable=False),
        sa.Column("spoken_text", sa.Text(), nullable=False),
        sa.Column("start_ms", sa.Integer(), nullable=False),
        sa.Column("end_ms", sa.Integer(), nullable=False),
        sa.Column("asset_type", sa.Text(), nullable=False),
        sa.Column("asset_storage_key", sa.Text(), nullable=False),
        sa.Column("applied_style_id", sa.Uuid(), sa.ForeignKey("style_skills.id"), nullable=True),
        sa.Column("motion_preset", sa.Text(), server_default=sa.text("'ken_burns_subtle'"), nullable=False),
        sa.CheckConstraint(
            "asset_type IN ('source_media', 'playwright_live', 'stock_openverse', 'hyperframes', 'user_upload')",
            name="ck_timeline_segments_asset_type",
        ),
    )

    op.create_table(
        "feedback_events",
        sa.Column("id", sa.Uuid(), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("job_id", sa.Uuid(), sa.ForeignKey("production_jobs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("creator_id", sa.Uuid(), sa.ForeignKey("creators.id", ondelete="CASCADE"), nullable=False),
        sa.Column("stage", sa.Text(), nullable=False),
        sa.Column("swipe_direction", sa.Text(), nullable=True),
        sa.Column("raw_feedback", sa.Text(), nullable=False),
        sa.Column("parsed_directives", postgresql.JSONB(), server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.Column("applied_to_memory", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("swipe_direction IN ('right', 'left', 'up', 'down')", name="ck_feedback_events_swipe"),
    )

    op.create_table(
        "token_usage_logs",
        sa.Column("id", sa.Uuid(), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("workspace_id", sa.Uuid(), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        sa.Column("job_id", sa.Uuid(), sa.ForeignKey("production_jobs.id", ondelete="SET NULL"), nullable=True),
        sa.Column("step_name", sa.Text(), nullable=False),
        sa.Column("model_name", sa.Text(), nullable=False),
        sa.Column("input_tokens", sa.Integer(), nullable=False),
        sa.Column("output_tokens", sa.Integer(), nullable=False),
        sa.Column("cost_inr", sa.Numeric(10, 4), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
    )
    op.create_index("ix_token_usage_logs_workspace_id", "token_usage_logs", ["workspace_id"])

    op.create_table(
        "publish_schedules",
        sa.Column("id", sa.Uuid(), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("job_id", sa.Uuid(), sa.ForeignKey("production_jobs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("creator_id", sa.Uuid(), sa.ForeignKey("creators.id", ondelete="CASCADE"), nullable=False),
        sa.Column("platform", sa.Text(), nullable=False),
        sa.Column("variant_storage_key", sa.Text(), nullable=False),
        sa.Column("caption", sa.Text(), nullable=False),
        sa.Column("dm_trigger_keyword", sa.Text(), nullable=True),
        sa.Column("dm_reply_payload", postgresql.JSONB(), nullable=True),
        sa.Column("scheduled_for", sa.DateTime(timezone=True), nullable=False),
        sa.Column("published_url", sa.Text(), nullable=True),
        sa.Column("metrics", postgresql.JSONB(), server_default=sa.text("'{}'::jsonb"), nullable=True),
        sa.Column("status", sa.Text(), server_default=sa.text("'scheduled'"), nullable=False),
        sa.CheckConstraint(
            "platform IN ('instagram', 'youtube_shorts', 'x', 'linkedin', 'external_webhook')",
            name="ck_publish_schedules_platform",
        ),
    )

    # RLS-ready policies for multi-tenant workspace isolation
    for table in (
        "creators",
        "feed_connectors",
        "style_skills",
        "topic_seeds",
        "production_jobs",
        "token_usage_logs",
    ):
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
    for table in (
        "publish_schedules",
        "token_usage_logs",
        "feedback_events",
        "timeline_segments",
        "script_revisions",
        "production_jobs",
        "topic_seeds",
        "style_skills",
        "feed_connectors",
        "creators",
        "workspace_members",
        "users",
        "workspaces",
    ):
        op.drop_table(table)
