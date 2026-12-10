from pathlib import Path

from app.services.persona_extractor import parse_persona_markdown
from app.services.phonetic_normalizer import normalize_tts_script


def test_parse_persona_markdown_gurek_and_gaurika():
    root = Path(__file__).resolve().parents[2]
    gurek_md = (root / "docs" / "examples" / "gurek_persona.md").read_text(encoding="utf-8")
    gaurika_md = (root / "docs" / "examples" / "gaurika_persona.md").read_text(encoding="utf-8")

    gurek = parse_persona_markdown(gurek_md)["persona_profile"]
    assert "Pragmatic Realist" in gurek["role"]
    assert "Game-changer" in gurek["taboo_words"]
    assert len(gurek["catchphrases"]) >= 3
    assert "Latency" in gurek["frequent_vocabulary"]

    gaurika = parse_persona_markdown(gaurika_md)["persona_profile"]
    assert "Visionary Builder" in gaurika["role"]
    assert "Boring" in gaurika["taboo_words"]
    assert gaurika["hook_formula"]


def test_deterministic_tts_phonetic_normalizer():
    raw = "NVIDIA's new GPU API costs $1.5k vs 40% slower LLM in 48h — **Insane** 3x!"
    normalized = normalize_tts_script(raw, {"NVIDIA": "en·vi·dee·aa"})
    assert "en·vi·dee·aa" in normalized
    assert "G P U" in normalized
    assert "A P I" in normalized
    assert "1.5 thousand dollars" in normalized
    assert "versus" in normalized
    assert "40 percent" in normalized
    assert "L L M" in normalized
    assert "48 hours" in normalized
    assert "3 times" in normalized
    assert "**" not in normalized
