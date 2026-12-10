import re
from typing import Any


def _clean_text(value: str) -> str:
    """Strip markdown bold/italic wrappers and normalize whitespace."""
    cleaned = re.sub(r"\*{1,2}([^*]+)\*{1,2}", r"\1", value)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


def _extract_inline_field(markdown: str, label: str) -> str:
    """Extract '**Label:** value' or '- **Label:** value' from markdown."""
    pattern = re.compile(
        rf"^(?:[-*]\s*)?\*\*{re.escape(label)}:\*\*\s*(.+)$",
        re.IGNORECASE | re.MULTILINE,
    )
    match = pattern.search(markdown)
    if not match:
        return ""
    return _clean_text(match.group(1))


def _extract_quoted_bullets(section_text: str) -> list[str]:
    """Extract bulleted or quoted items from a markdown sub-block."""
    items: list[str] = []
    for line in section_text.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        if stripped.startswith("❌") or stripped.startswith("- "):
            item = stripped.lstrip("-*❌").strip().strip('"').strip("'").strip("*")
            item = _clean_text(item)
            if item:
                items.append(item)
    return items


def _extract_section(markdown: str, heading_pattern: str) -> str:
    """Return text under a ## heading until the next ## heading."""
    pattern = re.compile(
        rf"^##+\s+[^\n]*{heading_pattern}[^\n]*\n(.*?)(?=^##+\s+|\Z)",
        re.IGNORECASE | re.MULTILINE | re.DOTALL,
    )
    match = pattern.search(markdown)
    return match.group(1).strip() if match else ""


def parse_persona_markdown(markdown: str) -> dict[str, Any]:
    """Deterministically parse a persona markdown guideline into structured Creator fields."""
    text = markdown or ""

    role = _extract_inline_field(text, "Role")
    positioning = _extract_inline_field(text, "Positioning")
    mission = _extract_inline_field(text, "Mission")
    target_audience = _extract_inline_field(text, "Target Audience")
    content_role = _extract_inline_field(text, "Content Role")
    visual_styling = _extract_inline_field(text, "Visual Styling")
    hook_formula = _extract_inline_field(text, "Hook Formula")
    engagement_question = _extract_inline_field(text, "Engagement Question")

    # Voice attributes section
    voice_section = _extract_section(text, r"Voice Attributes")
    voice_attributes: list[str] = []
    for line in voice_section.splitlines():
        stripped = line.strip()
        if stripped.startswith("- "):
            voice_attributes.append(_clean_text(stripped[2:]))

    # Tone across situations
    tone_section = _extract_section(text, r"Tone Across Situations")
    tone_lines = [
        _clean_text(line.lstrip("-* ").strip())
        for line in tone_section.splitlines()
        if line.strip() and not line.strip().startswith("---")
    ]
    tone_across_situations = " | ".join(tone_lines)

    # Pacing & Cadence
    pacing_section = _extract_section(text, r"Pacing\s*&\s*Cadence")
    pacing_lines = []
    for line in pacing_section.splitlines():
        s = line.strip()
        if not s or s.startswith("---") or "Visual Styling:" in s:
            continue
        pacing_lines.append(_clean_text(s.lstrip("-* ").strip()))
    pacing_cadence = " ".join(pacing_lines).strip()

    # Catchphrases, Frequent Vocabulary, Taboo Words
    lexicon_section = _extract_section(text, r"Catchphrases\s*&\s*Lexicon")
    catchphrases: list[str] = []
    frequent_vocabulary: list[str] = []
    taboo_words: list[str] = []

    if lexicon_section:
        key_phrases_match = re.search(
            r"\*\*Key Phrases:\*\*\s*\n(.*?)(?=\n-\s*\*\*|\Z)",
            lexicon_section,
            re.IGNORECASE | re.DOTALL,
        )
        if key_phrases_match:
            catchphrases = _extract_quoted_bullets(key_phrases_match.group(1))

        vocab_raw = _extract_inline_field(lexicon_section, "Frequent Vocabulary")
        if vocab_raw:
            frequent_vocabulary = [
                w.strip().rstrip(".") for w in vocab_raw.split(",") if w.strip()
            ]

        taboo_match = re.search(
            r"\*\*Taboo Words[^:]*:\*\*\s*\n(.*?)(?=\n##|\Z)",
            lexicon_section,
            re.IGNORECASE | re.DOTALL,
        )
        if taboo_match:
            taboo_words = _extract_quoted_bullets(taboo_match.group(1))

    profile = {
        "role": role,
        "positioning": positioning,
        "mission": mission,
        "target_audience": target_audience,
        "content_role": content_role,
        "voice_attributes": voice_attributes,
        "tone_across_situations": tone_across_situations,
        "pacing_cadence": pacing_cadence,
        "visual_styling": visual_styling,
        "catchphrases": catchphrases,
        "frequent_vocabulary": frequent_vocabulary,
        "taboo_words": taboo_words,
        "hook_formula": hook_formula,
        "engagement_question": engagement_question,
    }

    prompt_parts = [p for p in [role, positioning, mission, pacing_cadence] if p]
    if taboo_words:
        prompt_parts.append(f"Avoid taboo words: {', '.join(taboo_words)}.")
    suggested_brand_voice_prompt = " ".join(prompt_parts).strip()

    return {
        "persona_profile": profile,
        "suggested_brand_voice_prompt": suggested_brand_voice_prompt,
    }
