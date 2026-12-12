import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.core.security import AuthContext, get_auth_context
from app.models.tables import FeedConnector, TrendItem
from app.schemas.connector import (
    ConnectorCreate,
    ConnectorOut,
    ConnectorUpdate,
    TrendDashboardOut,
    TrendItemOut,
)
from app.services.connectors import fetch_connector_raw_items, score_and_triage_item

router = APIRouter(prefix="/connectors", tags=["connectors"])


@router.get("", response_model=list[ConnectorOut])
async def list_connectors(
    auth: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> list[FeedConnector]:
    stmt = select(FeedConnector).where(FeedConnector.workspace_id == auth.workspace_id)
    return list((await db.execute(stmt)).scalars().all())


@router.post("", response_model=ConnectorOut, status_code=status.HTTP_201_CREATED)
async def create_connector(
    payload: ConnectorCreate,
    auth: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> FeedConnector:
    connector = FeedConnector(workspace_id=auth.workspace_id, **payload.model_dump())
    db.add(connector)
    await db.commit()
    await db.refresh(connector)
    return connector


@router.patch("/{connector_id}", response_model=ConnectorOut)
async def update_connector(
    connector_id: uuid.UUID,
    payload: ConnectorUpdate,
    auth: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> FeedConnector:
    stmt = select(FeedConnector).where(
        FeedConnector.id == connector_id,
        FeedConnector.workspace_id == auth.workspace_id,
    )
    connector = (await db.execute(stmt)).scalar_one_or_none()
    if connector is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Connector not found")

    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(connector, field, value)
    await db.commit()
    await db.refresh(connector)
    return connector


@router.delete("/{connector_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_connector(
    connector_id: uuid.UUID,
    auth: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> None:
    stmt = select(FeedConnector).where(
        FeedConnector.id == connector_id,
        FeedConnector.workspace_id == auth.workspace_id,
    )
    connector = (await db.execute(stmt)).scalar_one_or_none()
    if connector is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Connector not found")
    await db.delete(connector)
    await db.commit()


@router.post("/{connector_id}/poll", response_model=list[TrendItemOut])
async def poll_connector(
    connector_id: uuid.UUID,
    auth: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> list[TrendItemOut]:
    """Fetch, score, and persist scraped items for a connector."""
    stmt = select(FeedConnector).where(
        FeedConnector.id == connector_id,
        FeedConnector.workspace_id == auth.workspace_id,
    )
    connector = (await db.execute(stmt)).scalar_one_or_none()
    if connector is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Connector not found")

    existing_urls_stmt = select(TrendItem.url).where(TrendItem.workspace_id == auth.workspace_id)
    seen_urls = set((await db.execute(existing_urls_stmt)).scalars().all())

    raw_items = await fetch_connector_raw_items(connector.connector_type, connector.endpoint_url, connector.config)
    created_items: list[TrendItem] = []

    for raw in raw_items:
        score, item_status, drop_reason, metrics = score_and_triage_item(
            title=raw["title"],
            summary=raw["summary"],
            published_at=raw["published_at"],
            engagement=raw["engagement"],
            seen_urls=seen_urls,
            url=raw["url"],
        )
        seen_urls.add(raw["url"])
        item = TrendItem(
            workspace_id=auth.workspace_id,
            connector_id=connector.id,
            title=raw["title"],
            url=raw["url"],
            published_at=raw["published_at"],
            summary=raw["summary"],
            score=score,
            status=item_status,
            drop_reason=drop_reason,
            metrics=metrics,
        )
        db.add(item)
        created_items.append(item)

    connector.last_polled_at = datetime.now(timezone.utc)
    await db.commit()

    out: list[TrendItemOut] = []
    for item in created_items:
        await db.refresh(item)
        out.append(TrendItemOut(**item.__dict__, connector_name=connector.name))
    return out


@router.get("/items", response_model=TrendDashboardOut)
async def list_trend_items(
    status_filter: str | None = Query(default=None, alias="status"),
    sort_by: str = Query(default="created_at"),
    sort_dir: str = Query(default="desc"),
    auth: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> TrendDashboardOut:
    """Return scraped trend items with scoring metrics and shortlist/drop breakdown."""
    sort_col = {
        "published_at": TrendItem.published_at,
        "created_at": TrendItem.created_at,
        "score": TrendItem.score,
    }.get(sort_by, TrendItem.created_at)
    is_asc = sort_dir.lower() == "asc"
    primary_order = (
        sort_col.asc().nulls_last() if is_asc else sort_col.desc().nulls_last()
    )
    stmt = (
        select(TrendItem, FeedConnector.name)
        .join(FeedConnector, FeedConnector.id == TrendItem.connector_id)
        .where(TrendItem.workspace_id == auth.workspace_id)
        .order_by(primary_order, TrendItem.score.desc())
        .limit(200)
    )
    rows = (await db.execute(stmt)).all()

    all_items = [
        TrendItemOut(
            id=item.id,
            connector_id=item.connector_id,
            connector_name=cname,
            title=item.title,
            url=item.url,
            published_at=item.published_at,
            summary=item.summary,
            score=item.score,
            status=item.status,
            drop_reason=item.drop_reason,
            metrics=item.metrics,
            created_at=item.created_at,
        )
        for item, cname in rows
    ]

    shortlisted = sum(1 for i in all_items if i.status == "shortlisted")
    dropped = sum(1 for i in all_items if i.status == "dropped")
    promoted = sum(1 for i in all_items if i.status == "promoted")
    avg_score = round(sum(i.score for i in all_items) / len(all_items), 1) if all_items else 0.0

    filtered = [i for i in all_items if not status_filter or i.status == status_filter]
    return TrendDashboardOut(
        total_scraped=len(all_items),
        shortlisted_count=shortlisted,
        dropped_count=dropped,
        promoted_count=promoted,
        avg_score=avg_score,
        items=filtered,
    )
