from decimal import Decimal
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.security import hash_password
from app.models.tables import Creator, FeedConnector, User, Workspace, WorkspaceMember
from app.services.persona_extractor import parse_persona_markdown


def _load_example_persona(filename: str) -> dict:
    """Load and parse a persona markdown file from docs/examples if available."""
    for base in (
        Path(__file__).resolve().parent / "example_personas",
        Path("/app/docs/examples"),
        Path(__file__).resolve().parents[3] / "docs" / "examples",
    ):
        target = base / filename
        if target.is_file():
            return parse_persona_markdown(target.read_text(encoding="utf-8")).get("persona_profile", {})
    return {}


async def seed_initial_data(db: AsyncSession) -> None:
    """Idempotently seed default workspace, admin user, and starter creator profiles."""
    ws_stmt = select(Workspace).limit(1)
    workspace = (await db.execute(ws_stmt)).scalar_one_or_none()
    if workspace is None:
        workspace = Workspace(name="Director Sahab Studio")
        db.add(workspace)
        await db.flush()

    user_stmt = select(User).where(User.email == settings.ADMIN_EMAIL)
    admin = (await db.execute(user_stmt)).scalar_one_or_none()
    if admin is None:
        admin = User(
            email=settings.ADMIN_EMAIL,
            password_hash=hash_password(settings.ADMIN_PASSWORD),
            full_name="Director Admin",
        )
        db.add(admin)
        await db.flush()

    member_stmt = select(WorkspaceMember).where(
        WorkspaceMember.workspace_id == workspace.id,
        WorkspaceMember.user_id == admin.id,
    )
    member = (await db.execute(member_stmt)).scalar_one_or_none()
    if member is None:
        db.add(WorkspaceMember(workspace_id=workspace.id, user_id=admin.id, role="owner"))

    gurek_persona = _load_example_persona("gurek_persona.md")
    gaurika_persona = _load_example_persona("gaurika_persona.md")

    creator_stmt = select(Creator).where(Creator.workspace_id == workspace.id)
    existing_creators = list((await db.execute(creator_stmt)).scalars().all())
    if not existing_creators:
        starter_creators = [
            Creator(
                workspace_id=workspace.id,
                handle="@gurek.work",
                display_name="Gurek",
                brand_voice_prompt="Pragmatic AI engineer & founder. Direct, benchmark-driven, zero fluff.",
                persona_profile=gurek_persona,
                phonetic_dictionary={"NVIDIA": "en·vi·dee·aa", "API": "ay·pee·eye"},
                default_speech_rate=Decimal("1.15"),
                voicestudio_voice_id="placeholder_gurek_voice_id",
                heygen_look_pool=["placeholder_gurek_look_1"],
                platform_cta_configs={
                    "instagram": {"outro": "Comment 'STACK' for the repo link."},
                    "youtube_shorts": {"outro": "Full breakdown linked in the pinned comment."},
                },
            ),
            Creator(
                workspace_id=workspace.id,
                handle="@artificial.gaurika",
                display_name="Gaurika",
                brand_voice_prompt="Curious, high-energy AI researcher. Clear analogies, fast-paced hooks.",
                persona_profile=gaurika_persona,
                phonetic_dictionary={"NVIDIA": "en·vi·dee·aa", "LLM": "el·el·em"},
                default_speech_rate=Decimal("1.20"),
                voicestudio_voice_id="placeholder_gaurika_voice_id",
                heygen_look_pool=["placeholder_gaurika_look_1"],
                platform_cta_configs={
                    "instagram": {"outro": "Comment 'AI' and I'll DM you the guide."},
                    "youtube_shorts": {"outro": "Check the description for the benchmark sheet."},
                },
            ),
        ]
        db.add_all(starter_creators)
    else:
        for c in existing_creators:
            if not c.persona_profile:
                if "gurek" in c.handle.lower() and gurek_persona:
                    c.persona_profile = gurek_persona
                elif "gaurika" in c.handle.lower() and gaurika_persona:
                    c.persona_profile = gaurika_persona

    conn_stmt = select(FeedConnector).where(FeedConnector.workspace_id == workspace.id).limit(1)
    existing_conn = (await db.execute(conn_stmt)).scalar_one_or_none()
    if existing_conn is None:
        starter_connectors = [
            FeedConnector(
                workspace_id=workspace.id,
                name="Hacker News Top Stories",
                connector_type="hacker_news",
                endpoint_url="https://hacker-news.firebaseio.com/v0/topstories.json",
                config={"limit": 15, "keywords": ["ai", "llm", "gpu", "agent", "open source", "python"]},
                is_active=True,
                poll_interval_mins=60,
            ),
            FeedConnector(
                workspace_id=workspace.id,
                name="GitHub Trending AI Repos",
                connector_type="github_trending",
                endpoint_url="https://api.github.com/search/repositories?q=topic:ai+sort:stars&order=desc&per_page=10",
                config={"limit": 10},
                is_active=True,
                poll_interval_mins=120,
            ),
            FeedConnector(
                workspace_id=workspace.id,
                name="HuggingFace Blog RSS",
                connector_type="rss",
                endpoint_url="https://huggingface.co/blog/feed.xml",
                config={"limit": 10},
                is_active=True,
                poll_interval_mins=180,
            ),
        ]
        db.add_all(starter_connectors)

    await db.commit()
