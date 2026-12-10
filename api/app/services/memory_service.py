import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.tables import Creator, FeedbackEvent, ProductionJob, ScriptRevision


async def _resolve_approved_hook_text(db: AsyncSession, job_id: uuid.UUID) -> str | None:
    """Return the selected hook's display_text for a job's active revision, if available."""
    job = (
        await db.execute(select(ProductionJob).where(ProductionJob.id == job_id))
    ).scalar_one_or_none()
    if job is None or job.selected_hook_index is None:
        return None

    rev = (
        await db.execute(
            select(ScriptRevision).where(
                ScriptRevision.job_id == job_id,
                ScriptRevision.revision_number == job.active_revision,
            )
        )
    ).scalar_one_or_none()
    if rev is None or not rev.hooks:
        return None

    idx = job.selected_hook_index - 1
    if 0 <= idx < len(rev.hooks):
        hook = rev.hooks[idx]
        if isinstance(hook, dict):
            return hook.get("display_text") or hook.get("text")
        if isinstance(hook, str):
            return hook
    return None


async def record_preference_memory(
    db: AsyncSession,
    job_id: uuid.UUID,
    creator_id: uuid.UUID,
    stage: str,
    swipe_direction: str,
    reason_or_note: str | None = None,
    *,
    commit: bool = True,
) -> FeedbackEvent:
    """Persist a FeedbackEvent(applied_to_memory=True) for creator preference learning."""
    note = (reason_or_note or "").strip()
    raw_feedback = note if note else f"{swipe_direction} at {stage}"

    parsed_directives: dict[str, Any] = {
        "stage": stage,
        "swipe_direction": swipe_direction,
    }
    if note:
        parsed_directives["note"] = note

    if swipe_direction == "right":
        approved_hook = await _resolve_approved_hook_text(db, job_id)
        if approved_hook:
            parsed_directives["approved_hook"] = approved_hook
    elif swipe_direction == "left":
        parsed_directives["rejection_reason"] = raw_feedback

    event = FeedbackEvent(
        job_id=job_id,
        creator_id=creator_id,
        stage=stage,
        swipe_direction=swipe_direction,
        raw_feedback=raw_feedback,
        parsed_directives=parsed_directives,
        applied_to_memory=True,
    )
    db.add(event)
    if commit:
        await db.commit()
        await db.refresh(event)
    else:
        await db.flush()
    return event


async def get_creator_memory_summary(
    db: AsyncSession,
    creator_id: uuid.UUID,
    limit: int = 20,
) -> dict[str, Any]:
    """Aggregate recent approved hooks and rejection reasons for a creator."""
    creator = (
        await db.execute(select(Creator).where(Creator.id == creator_id))
    ).scalar_one_or_none()

    stmt = (
        select(FeedbackEvent)
        .where(
            FeedbackEvent.creator_id == creator_id,
            FeedbackEvent.applied_to_memory.is_(True),
        )
        .order_by(FeedbackEvent.created_at.desc())
        .limit(limit * 3)
    )
    events = list((await db.execute(stmt)).scalars().all())

    approved_hooks: list[dict[str, Any]] = []
    rejection_reasons: list[dict[str, Any]] = []

    for ev in events:
        directives = ev.parsed_directives or {}
        if ev.swipe_direction == "right":
            hook_text = directives.get("approved_hook") or ev.raw_feedback
            if len(approved_hooks) < limit:
                approved_hooks.append(
                    {
                        "job_id": str(ev.job_id),
                        "stage": ev.stage,
                        "hook_text": hook_text,
                        "created_at": ev.created_at.isoformat(),
                    }
                )
        elif ev.swipe_direction == "left":
            reason = directives.get("rejection_reason") or ev.raw_feedback
            if len(rejection_reasons) < limit:
                rejection_reasons.append(
                    {
                        "job_id": str(ev.job_id),
                        "stage": ev.stage,
                        "reason": reason,
                        "created_at": ev.created_at.isoformat(),
                    }
                )

    return {
        "creator_id": str(creator_id),
        "creator_handle": creator.handle if creator else None,
        "total_events": len(events),
        "approved_hooks": approved_hooks,
        "rejection_reasons": rejection_reasons,
    }
