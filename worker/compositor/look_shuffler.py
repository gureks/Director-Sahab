import random
from typing import Any, Sequence


def choose_non_repeating_look(
    look_pool: Sequence[str],
    last_used_look: str | None = None,
    *,
    rng: random.Random | None = None,
) -> str:
    """Select the next HeyGen avatar look from the creator's pool without repeating last_used_look.

    When ``len(pool) >= 2`` and ``last_used_look`` is present in the pool,
    ``last_used_look`` is excluded from the candidate set so consecutive renders
    never reuse the same outfit/setting.
    """
    cleaned_pool = [str(look).strip() for look in look_pool if str(look).strip()]
    if not cleaned_pool:
        raise ValueError("Creator.heygen_look_pool must contain at least one avatar_id")

    if len(cleaned_pool) >= 2 and last_used_look and last_used_look in cleaned_pool:
        candidates = [look for look in cleaned_pool if look != last_used_look]
    else:
        candidates = cleaned_pool

    chooser = rng if rng is not None else random
    return chooser.choice(candidates)


def select_and_update_look(
    creator: Any,
    job: Any,
    *,
    rng: random.Random | None = None,
) -> str:
    """Choose a non-repeating look for ``job``, updating ``creator.last_used_look`` and ``job.chosen_avatar_look``."""
    pool = getattr(creator, "heygen_look_pool", None) or []
    last_used = getattr(creator, "last_used_look", None)
    chosen = choose_non_repeating_look(pool, last_used, rng=rng)
    creator.last_used_look = chosen
    job.chosen_avatar_look = chosen
    return chosen


async def assign_job_avatar_look(
    creator: Any,
    job: Any,
    db: Any | None = None,
    *,
    rng: random.Random | None = None,
) -> str:
    """Async wrapper that selects a non-repeating look and persists changes if ``db`` is provided."""
    chosen = select_and_update_look(creator, job, rng=rng)
    if db is not None:
        db.add(creator)
        db.add(job)
        await db.commit()
        await db.refresh(creator)
        await db.refresh(job)
    return chosen
