"""3-Stage Source Ingestion & Asset Harvester for articles, blogs, and GitHub repositories."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import urljoin, urlparse

import httpx
from bs4 import BeautifulSoup
import trafilatura

BROWSER_UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

EXCLUDED_DOMAINS_OR_PATTERNS = (
    "shields.io",
    "img.shields.io",
    "avatars.githubusercontent.com",
    "badge.fury.io",
    "badgen.net",
    "favicon",
    ".svg",
)


@dataclass(frozen=True)
class HarvestedAsset:
    """A locally downloaded or captured source asset tagged with section context."""

    path: str
    source_url: str
    heading: str
    kind: str  # "repo_media" | "article_media" | "playwright_hero" | "playwright_code" | "playwright_benchmarks"
    width: int = 0
    height: int = 0


@dataclass
class HarvestResult:
    """Complete output of the 3-Stage Source Ingestion & Asset Harvester."""

    source_url: str
    is_software_repo: bool
    full_markdown: str
    metadata: dict[str, Any] = field(default_factory=dict)
    assets: list[HarvestedAsset] = field(default_factory=list)


def is_software_or_repo_url(url: str | None) -> bool:
    """Return True if URL points to a software repo, docs, or technical release page."""
    if not url:
        return False
    lower = url.lower()
    return any(
        host in lower
        for host in ("github.com", "gitlab.com", "huggingface.co", "pypi.org", "npmjs.com", "arxiv.org")
    )


def _parse_github_owner_repo(url: str) -> tuple[str, str] | None:
    parsed = urlparse(url)
    if "github.com" not in parsed.netloc.lower():
        return None
    parts = [p for p in parsed.path.strip("/").split("/") if p]
    if len(parts) >= 2:
        return parts[0], parts[1].removesuffix(".git")
    return None


def _nearest_heading_for_tag(tag: Any) -> str:
    """Find surrounding figcaption or nearest preceding h1/h2/h3 heading."""
    if tag is None:
        return "Overview"
    fig = tag.find_parent("figure")
    if fig:
        cap = fig.find("figcaption")
        if cap and cap.get_text(strip=True):
            return cap.get_text(strip=True)[:120]
    prev_h = tag.find_previous(["h1", "h2", "h3"])
    if prev_h and prev_h.get_text(strip=True):
        return prev_h.get_text(strip=True)[:120]
    alt = (tag.get("alt") or "").strip()
    return alt[:120] if alt else "Overview"


def _is_excluded_media_url(url: str) -> bool:
    lower = url.lower()
    return any(pat in lower for pat in EXCLUDED_DOMAINS_OR_PATTERNS)


async def extract_full_source_and_candidates(
    url: str,
    client: httpx.AsyncClient,
) -> tuple[str, dict[str, Any], list[dict[str, str]]]:
    """Stage 1: Extract full markdown body, metadata, and candidate media URLs."""
    candidates: list[dict[str, str]] = []
    seen_urls: set[str] = set()
    metadata: dict[str, Any] = {}
    full_parts: list[str] = []

    def _add_candidate(raw_url: str | None, heading: str, kind: str) -> None:
        if not raw_url:
            return
        abs_url = urljoin(url, raw_url.strip())
        if not abs_url.startswith(("http://", "https://")) or abs_url in seen_urls:
            return
        if _is_excluded_media_url(abs_url):
            return
        seen_urls.add(abs_url)
        candidates.append({"url": abs_url, "heading": heading or "Overview", "kind": kind})

    # GitHub API enrichment
    gh = _parse_github_owner_repo(url)
    if gh:
        owner, repo = gh
        gh_headers = {"Accept": "application/vnd.github+json", "User-Agent": BROWSER_UA}
        try:
            r_repo = await client.get(f"https://api.github.com/repos/{owner}/{repo}", headers=gh_headers)
            if r_repo.status_code == 200:
                rdata = r_repo.json()
                metadata["stars"] = rdata.get("stargazers_count", 0)
                metadata["description"] = rdata.get("description") or ""
                metadata["default_branch"] = rdata.get("default_branch") or "main"
        except Exception:
            pass

        try:
            r_rel = await client.get(f"https://api.github.com/repos/{owner}/{repo}/releases/latest", headers=gh_headers)
            if r_rel.status_code == 200:
                metadata["latest_release"] = r_rel.json().get("tag_name")
        except Exception:
            pass

        branch = metadata.get("default_branch", "main")
        for doc_path in ("README.md", "docs/architecture.md", "docs/README.md"):
            try:
                r_doc = await client.get(
                    f"https://raw.githubusercontent.com/{owner}/{repo}/{branch}/{doc_path}",
                    headers={"User-Agent": BROWSER_UA},
                )
                if r_doc.status_code == 200 and r_doc.text.strip():
                    full_parts.append(f"## {doc_path}\n{r_doc.text}")
                    # Extract markdown/HTML images inside README/docs
                    for alt, img_rel in re.findall(r"!\[([^\]]*)\]\(([^)]+)\)", r_doc.text):
                        img_abs = urljoin(f"https://raw.githubusercontent.com/{owner}/{repo}/{branch}/{doc_path}", img_rel.split()[0])
                        _add_candidate(img_abs, alt or doc_path, "repo_media")
                    for img_rel in re.findall(r'<img[^>]+src=["\']([^"\']+)["\']', r_doc.text, re.IGNORECASE):
                        img_abs = urljoin(f"https://raw.githubusercontent.com/{owner}/{repo}/{branch}/{doc_path}", img_rel)
                        _add_candidate(img_abs, doc_path, "repo_media")
            except Exception:
                pass

    # HTML fetch + trafilatura + BeautifulSoup4
    try:
        resp = await client.get(url, headers={"User-Agent": BROWSER_UA}, follow_redirects=True)
        if resp.status_code == 200 and resp.text:
            html_text = resp.text
            clean_body = trafilatura.extract(html_text, include_comments=False, output_format="markdown") or ""
            if clean_body:
                full_parts.append(clean_body)

            soup = BeautifulSoup(html_text, "html.parser")
            for meta_prop in ("og:image", "twitter:image"):
                tag = soup.find("meta", attrs={"property": meta_prop}) or soup.find("meta", attrs={"name": meta_prop})
                if tag and tag.get("content"):
                    _add_candidate(tag["content"], "Hero", "repo_media" if gh else "article_media")

            for img in soup.find_all("img"):
                src = img.get("src") or img.get("data-src")
                _add_candidate(src, _nearest_heading_for_tag(img), "repo_media" if gh else "article_media")

            for vid in soup.find_all("video"):
                src = vid.get("src") or (vid.find("source").get("src") if vid.find("source") else None)
                _add_candidate(src, _nearest_heading_for_tag(vid), "repo_media" if gh else "article_media")
    except Exception:
        pass

    full_markdown = "\n\n".join(p for p in full_parts if p).strip()
    return full_markdown, metadata, candidates


async def download_and_filter_assets(
    candidates: list[dict[str, str]],
    out_dir: Path,
    client: httpx.AsyncClient,
    min_width: int = 400,
    max_assets: int = 8,
) -> list[HarvestedAsset]:
    """Stage 2: Download candidate images/GIFs/MP4s locally and filter out icons/small badges."""
    out_dir.mkdir(parents=True, exist_ok=True)
    saved: list[HarvestedAsset] = []

    for idx, cand in enumerate(candidates):
        if len(saved) >= max_assets:
            break
        media_url = cand["url"]
        try:
            resp = await client.get(media_url, headers={"User-Agent": BROWSER_UA}, follow_redirects=True)
            if resp.status_code != 200 or not resp.content:
                continue
        except Exception:
            continue

        ext = Path(urlparse(media_url).path).suffix.lower()
        if ext not in {".png", ".jpg", ".jpeg", ".webp", ".gif", ".mp4", ".webm"}:
            ctype = resp.headers.get("content-type", "").lower()
            ext = ".mp4" if "mp4" in ctype else (".gif" if "gif" in ctype else ".png")

        dest = out_dir / f"harvest_{idx}{ext}"
        dest.write_bytes(resp.content)

        width, height = 0, 0
        if ext in {".png", ".jpg", ".jpeg", ".webp", ".gif"}:
            try:
                from PIL import Image  # type: ignore[import-not-found]

                with Image.open(dest) as im:
                    width, height = im.size
                if width < min_width:
                    dest.unlink(missing_ok=True)
                    continue
            except Exception:
                # Keep if Pillow cannot decode but file is non-trivial (>15KB)
                if dest.stat().st_size < 15000:
                    dest.unlink(missing_ok=True)
                    continue

        saved.append(
            HarvestedAsset(
                path=str(dest),
                source_url=media_url,
                heading=cand["heading"],
                kind=cand["kind"],
                width=width,
                height=height,
            )
        )

    return saved


async def capture_targeted_dom_crops(
    url: str,
    out_dir: Path,
) -> list[HarvestedAsset]:
    """Stage 3: Capture 3 targeted Playwright DOM crops: Hero, Architecture/Code, Benchmarks/Tables."""
    try:
        from playwright.async_api import async_playwright  # type: ignore[import-not-found]
    except Exception:
        return []

    out_dir.mkdir(parents=True, exist_ok=True)
    crops: list[HarvestedAsset] = []

    targets = [
        ("playwright_hero", "Hero / Title", "h1, header, article h1, .markdown-body h1"),
        ("playwright_code", "Architecture / Code", "pre, code, .highlight, .markdown-body h2"),
        ("playwright_benchmarks", "Benchmarks / Tables", "table, .markdown-body table, section"),
    ]

    try:
        async with async_playwright() as pw:
            browser = await pw.chromium.launch(headless=True)
            try:
                page = await browser.new_page(viewport={"width": 1080, "height": 960})
                await page.goto(url, wait_until="domcontentloaded", timeout=15000)

                for kind, heading, selector in targets:
                    dest = out_dir / f"dom_{kind}.png"
                    await page.evaluate(
                        """(sel) => {
                            const el = document.querySelector(sel) || document.body;
                            if (el) {
                                el.style.border = '2px solid #F59E0B';
                                el.style.background = 'rgba(245, 158, 11, 0.18)';
                                el.style.borderRadius = '8px';
                                el.scrollIntoView({ block: 'center', behavior: 'instant' });
                            }
                        }""",
                        selector,
                    )
                    await page.screenshot(path=str(dest))
                    if dest.is_file() and dest.stat().st_size > 0:
                        crops.append(
                            HarvestedAsset(
                                path=str(dest),
                                source_url=url,
                                heading=heading,
                                kind=kind,
                                width=1080,
                                height=960,
                            )
                        )
            finally:
                await browser.close()
    except Exception:
        return crops

    return crops


async def harvest_source_assets(
    source_url: str,
    out_dir: Path | str,
    transport: httpx.AsyncBaseTransport | None = None,
    playwright_crops_fn: Any = None,
) -> HarvestResult:
    """Execute the full 3-Stage Source Ingestion & Asset Harvester."""
    dest_dir = Path(out_dir)
    dest_dir.mkdir(parents=True, exist_ok=True)

    async with httpx.AsyncClient(timeout=15.0, transport=transport) as client:
        full_md, metadata, candidates = await extract_full_source_and_candidates(source_url, client)
        downloaded = await download_and_filter_assets(candidates, dest_dir, client)

    crops_fn = playwright_crops_fn or capture_targeted_dom_crops
    dom_crops = await crops_fn(source_url, dest_dir)

    return HarvestResult(
        source_url=source_url,
        is_software_repo=is_software_or_repo_url(source_url),
        full_markdown=full_md,
        metadata=metadata,
        assets=[*downloaded, *dom_crops],
    )
