import asyncio
import os
import uuid
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Any, Callable

import httpx

REQUIRED_STAGE = "AVATAR_RENDERING"
DEFAULT_HEYGEN_API_URL = "https://api.heygen.com/v3/videos"
DEFAULT_HEYGEN_COST_PER_SEC_USD = Decimal("0.01")
DEFAULT_USD_TO_INR_RATE = Decimal("92.69")


class HeyGenGateError(PermissionError):
    """Raised when a paid HeyGen render is attempted without passing the Zero-Dollar Gate."""


class HeyGenConfigError(RuntimeError):
    """Raised when HEYGEN_API_KEY is missing for a gated render."""


class HeyGenRenderError(RuntimeError):
    """Raised when HeyGen video generation fails or times out."""


def ensure_heygen_gate(*, stage: str, explicit_approval: bool) -> None:
    """Enforce the Hard Zero-Dollar Gate before any HeyGen API call can be made."""
    if explicit_approval is not True:
        raise HeyGenGateError(
            "Zero-Dollar Gate blocked HeyGen call: explicit_approval must be True."
        )
    if stage != REQUIRED_STAGE:
        raise HeyGenGateError(
            f"Zero-Dollar Gate blocked HeyGen call: stage must be '{REQUIRED_STAGE}', got '{stage}'."
        )


def calculate_heygen_cost_usd(
    duration_sec: float | int,
    cost_per_sec_usd: Decimal | float | str | None = None,
) -> Decimal:
    """Calculate HeyGen USD cost as duration_sec * HEYGEN_COST_PER_SEC_USD."""
    rate = (
        Decimal(str(cost_per_sec_usd))
        if cost_per_sec_usd is not None
        else Decimal(os.getenv("HEYGEN_COST_PER_SEC_USD", str(DEFAULT_HEYGEN_COST_PER_SEC_USD)))
    )
    seconds = Decimal(str(max(0.0, float(duration_sec))))
    return (seconds * rate).quantize(Decimal("0.0001"))


def build_heygen_cost_ledger_entry(
    *,
    workspace_id: uuid.UUID | str,
    job_id: uuid.UUID | str | None,
    duration_sec: float | int,
    cost_per_sec_usd: Decimal | float | str | None = None,
    usd_to_inr_rate: Decimal | float | str | None = None,
    model_name: str = "heygen-avatar-iii",
) -> dict[str, Any]:
    """Build a structured token_usage_logs ledger payload for a HeyGen render."""
    cost_usd = calculate_heygen_cost_usd(duration_sec, cost_per_sec_usd=cost_per_sec_usd)
    fx = (
        Decimal(str(usd_to_inr_rate))
        if usd_to_inr_rate is not None
        else Decimal(os.getenv("USD_TO_INR_RATE", str(DEFAULT_USD_TO_INR_RATE)))
    )
    cost_inr = (cost_usd * fx).quantize(Decimal("0.0001"))
    return {
        "workspace_id": workspace_id,
        "job_id": job_id,
        "step_name": "heygen_avatar_render",
        "model_name": model_name,
        "input_tokens": int(round(max(0.0, float(duration_sec)))),
        "output_tokens": 0,
        "cost_usd": cost_usd,
        "cost_inr": cost_inr,
    }


@dataclass(slots=True)
class HeyGenRenderResult:
    video_id: str
    video_url: str
    output_path: Path | None
    duration_sec: float
    cost_usd: Decimal
    cost_inr: Decimal
    ledger_entry: dict[str, Any]


class HeyGenClient:
    """Configurable HeyGen Avatar III client with built-in Hard Zero-Dollar Gate."""

    def __init__(
        self,
        *,
        api_key: str | None = None,
        api_url: str | None = None,
        cost_per_sec_usd: float | Decimal | str | None = None,
        usd_to_inr_rate: float | Decimal | str | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
        timeout: float = 30.0,
    ) -> None:
        self.api_key = (api_key if api_key is not None else os.getenv("HEYGEN_API_KEY", "")).strip()
        self.api_url = (api_url or os.getenv("HEYGEN_API_URL") or DEFAULT_HEYGEN_API_URL).strip()
        raw_cost = (
            cost_per_sec_usd
            if cost_per_sec_usd is not None
            else os.getenv("HEYGEN_COST_PER_SEC_USD", str(DEFAULT_HEYGEN_COST_PER_SEC_USD))
        )
        self.cost_per_sec_usd = Decimal(str(raw_cost))
        raw_fx = (
            usd_to_inr_rate
            if usd_to_inr_rate is not None
            else os.getenv("USD_TO_INR_RATE", str(DEFAULT_USD_TO_INR_RATE))
        )
        self.usd_to_inr_rate = Decimal(str(raw_fx))
        self.transport = transport
        self.timeout = timeout

    def _build_client(self) -> httpx.AsyncClient:
        kwargs: dict[str, Any] = {"timeout": self.timeout}
        if self.transport is not None:
            kwargs["transport"] = self.transport
        return httpx.AsyncClient(**kwargs)

    def _headers(self) -> dict[str, str]:
        return {
            "X-Api-Key": self.api_key,
            "Content-Type": "application/json",
            "Accept": "application/json",
        }

    @staticmethod
    def build_avatar_iii_payload(
        *,
        avatar_id: str,
        audio_url: str,
        resolution: str = "1080p",
    ) -> dict[str, Any]:
        """Construct the HeyGen Avatar III request payload."""
        return {
            "engine": {"type": "avatar_iii"},
            "avatar_id": avatar_id,
            "audio_url": audio_url,
            "resolution": resolution,
        }

    async def submit_avatar_job(
        self,
        *,
        avatar_id: str,
        audio_url: str,
        stage: str,
        explicit_approval: bool,
        resolution: str = "1080p",
    ) -> str:
        """Submit a HeyGen Avatar III render job after enforcing the Zero-Dollar Gate."""
        ensure_heygen_gate(stage=stage, explicit_approval=explicit_approval)
        if not self.api_key:
            raise HeyGenConfigError("HEYGEN_API_KEY is required to submit a HeyGen render.")

        payload = self.build_avatar_iii_payload(
            avatar_id=avatar_id,
            audio_url=audio_url,
            resolution=resolution,
        )
        async with self._build_client() as client:
            resp = await client.post(self.api_url, json=payload, headers=self._headers())
            resp.raise_for_status()
            body = resp.json()

        video_id = body.get("video_id") or (body.get("data") or {}).get("video_id")
        if not video_id:
            raise HeyGenRenderError(f"HeyGen response missing video_id: {body}")
        return str(video_id)

    async def get_status(
        self,
        video_id: str,
        *,
        stage: str,
        explicit_approval: bool,
    ) -> dict[str, Any]:
        """Fetch render status for a submitted HeyGen video_id."""
        ensure_heygen_gate(stage=stage, explicit_approval=explicit_approval)
        if not self.api_key:
            raise HeyGenConfigError("HEYGEN_API_KEY is required to query HeyGen status.")

        status_url = f"{self.api_url.rstrip('/')}/{video_id}"
        async with self._build_client() as client:
            resp = await client.get(status_url, headers=self._headers())
            resp.raise_for_status()
            body = resp.json()
        return body.get("data") if isinstance(body.get("data"), dict) else body

    async def poll_status(
        self,
        video_id: str,
        *,
        stage: str,
        explicit_approval: bool,
        poll_interval_sec: float = 2.0,
        max_attempts: int = 120,
    ) -> dict[str, Any]:
        """Poll HeyGen until the video render completes or fails."""
        ensure_heygen_gate(stage=stage, explicit_approval=explicit_approval)
        for attempt in range(max_attempts):
            data = await self.get_status(
                video_id,
                stage=stage,
                explicit_approval=explicit_approval,
            )
            status_val = str(data.get("status", "")).lower()
            if status_val in {"completed", "done", "succeeded"}:
                return data
            if status_val in {"failed", "error", "cancelled"}:
                raise HeyGenRenderError(f"HeyGen render {video_id} failed: {data.get('error') or data}")
            if attempt < max_attempts - 1 and poll_interval_sec > 0:
                await asyncio.sleep(poll_interval_sec)

        raise HeyGenRenderError(f"HeyGen render {video_id} timed out after {max_attempts} attempts.")

    async def download_mp4(self, video_url: str, output_path: Path | str) -> Path:
        """Download the rendered MP4 from HeyGen to ``output_path``."""
        dest = Path(output_path)
        dest.parent.mkdir(parents=True, exist_ok=True)
        async with self._build_client() as client:
            resp = await client.get(video_url)
            resp.raise_for_status()
            dest.write_bytes(resp.content)
        return dest

    async def log_cost(
        self,
        *,
        workspace_id: uuid.UUID | str,
        job_id: uuid.UUID | str | None,
        duration_sec: float | int,
        db: Any | None = None,
        cost_logger: Callable[[dict[str, Any]], Any] | None = None,
        token_log_model: Any | None = None,
    ) -> dict[str, Any]:
        """Compute HeyGen cost and persist it to token_usage_logs or a provided logger."""
        entry = build_heygen_cost_ledger_entry(
            workspace_id=workspace_id,
            job_id=job_id,
            duration_sec=duration_sec,
            cost_per_sec_usd=self.cost_per_sec_usd,
            usd_to_inr_rate=self.usd_to_inr_rate,
        )
        if cost_logger is not None:
            maybe_coro = cost_logger(entry)
            if asyncio.iscoroutine(maybe_coro):
                await maybe_coro
        elif db is not None:
            model_cls = token_log_model
            if model_cls is None:
                try:
                    from app.models.tables import TokenUsageLog

                    model_cls = TokenUsageLog
                except ImportError:
                    model_cls = None
            if model_cls is not None:
                row = model_cls(
                    workspace_id=entry["workspace_id"],
                    job_id=entry["job_id"],
                    step_name=entry["step_name"],
                    model_name=entry["model_name"],
                    input_tokens=entry["input_tokens"],
                    output_tokens=entry["output_tokens"],
                    cost_inr=entry["cost_inr"],
                )
                db.add(row)
                await db.commit()
                await db.refresh(row)
        return entry

    async def render_avatar(
        self,
        *,
        avatar_id: str,
        audio_url: str,
        stage: str,
        explicit_approval: bool,
        workspace_id: uuid.UUID | str,
        job_id: uuid.UUID | str | None = None,
        output_path: Path | str | None = None,
        poll_interval_sec: float = 2.0,
        max_attempts: int = 120,
        db: Any | None = None,
        cost_logger: Callable[[dict[str, Any]], Any] | None = None,
    ) -> HeyGenRenderResult:
        """Full gated flow: submit Avatar III job, poll status, download MP4, and log cost."""
        ensure_heygen_gate(stage=stage, explicit_approval=explicit_approval)
        video_id = await self.submit_avatar_job(
            avatar_id=avatar_id,
            audio_url=audio_url,
            stage=stage,
            explicit_approval=explicit_approval,
        )
        status_data = await self.poll_status(
            video_id,
            stage=stage,
            explicit_approval=explicit_approval,
            poll_interval_sec=poll_interval_sec,
            max_attempts=max_attempts,
        )
        video_url = str(status_data.get("video_url") or status_data.get("url") or "")
        if not video_url:
            raise HeyGenRenderError(f"HeyGen completed status missing video_url: {status_data}")

        saved_path: Path | None = None
        if output_path is not None:
            saved_path = await self.download_mp4(video_url, output_path)

        duration_sec = float(status_data.get("duration") or status_data.get("duration_sec") or 0.0)
        ledger_entry = await self.log_cost(
            workspace_id=workspace_id,
            job_id=job_id,
            duration_sec=duration_sec,
            db=db,
            cost_logger=cost_logger,
        )
        return HeyGenRenderResult(
            video_id=video_id,
            video_url=video_url,
            output_path=saved_path,
            duration_sec=duration_sec,
            cost_usd=ledger_entry["cost_usd"],
            cost_inr=ledger_entry["cost_inr"],
            ledger_entry=ledger_entry,
        )
