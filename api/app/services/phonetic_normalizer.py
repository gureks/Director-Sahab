import re

DEFAULT_TECH_PHONETICS: dict[str, str] = {
    "API": "A P I",
    "APIs": "A P I s",
    "GPU": "G P U",
    "GPUs": "G P U s",
    "CPU": "C P U",
    "LLM": "L L M",
    "LLMs": "L L M s",
    "CLI": "C L I",
    "SDK": "S D K",
    "UI": "U I",
    "UX": "U X",
    "AI": "A I",
    "TTS": "T T S",
    "STT": "S T T",
    "RAG": "rag",
    "MCP": "M C P",
    "JSON": "jay-son",
    "YAML": "yam-ul",
    "SQL": "sequel",
    "HTTP": "H T T P",
    "HTTPS": "H T T P S",
    "URL": "U R L",
    "URLs": "U R L s",
    "VRAM": "V ram",
    "CUDA": "koo-dah",
    "FFmpeg": "F F mpeg",
}


def normalize_tts_script(text: str, phonetic_dict: dict[str, str] | None = None) -> str:
    """Deterministically normalize script text for VoiceStudio TTS pronunciation.

    Applies creator-specific `phonetic_dict` overrides first, then expands common
    abbreviations, symbols, units, and punctuation into clean speakable prose.
    """
    if not text:
        return ""

    result = text.strip()

    # Strip markdown formatting artifacts without breaking snake_case tokens
    result = re.sub(r"[*`#]+", "", result)
    result = re.sub(r"(?<!\w)_+|_+(?!\w)", "", result)
    result = result.replace("—", ", ").replace("–", ", ").replace("--", ", ")

    # Track creator-defined tokens (case-insensitive) so defaults don't overwrite them
    custom = phonetic_dict or {}
    custom_lower = {k.lower() for k in custom if k}

    for token, phonetic in custom.items():
        if not token or not phonetic:
            continue
        pattern = re.compile(rf"\b{re.escape(token)}\b", re.IGNORECASE)
        result = pattern.sub(phonetic, result)

    for token, phonetic in DEFAULT_TECH_PHONETICS.items():
        if token.lower() in custom_lower:
            continue
        pattern = re.compile(rf"\b{re.escape(token)}\b")
        result = pattern.sub(phonetic, result)

    # Expand common shorthand, currency, percentages, multipliers, and durations
    result = re.sub(r"\$(\d+(?:\.\d+)?)\s*[kK]\b", r"\1 thousand dollars", result)
    result = re.sub(r"\$(\d+(?:\.\d+)?)\s*[mM]\b", r"\1 million dollars", result)
    result = re.sub(r"\$(\d+(?:\.\d+)?)\b", r"\1 dollars", result)
    result = re.sub(r"(\d+(?:\.\d+)?)\s*%", r"\1 percent", result)
    result = re.sub(r"\b(\d+(?:\.\d+)?)[xX]\b", r"\1 times", result)
    result = re.sub(r"\b(\d+)ms\b", r"\1 milliseconds", result, flags=re.IGNORECASE)
    result = re.sub(r"\b(\d+)h\b", r"\1 hours", result, flags=re.IGNORECASE)
    result = re.sub(r"\bvs\.?\b", "versus", result, flags=re.IGNORECASE)
    result = re.sub(r"\s+([,.!?])", r"\1", result)
    result = re.sub(r"\s{2,}", " ", result).strip()
    return result
