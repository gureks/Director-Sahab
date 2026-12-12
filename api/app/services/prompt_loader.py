import os
from pathlib import Path


def _find_prompts_dir() -> Path:
    env_dir = os.getenv("PROMPTS_DIR", "").strip()
    if env_dir:
        return Path(env_dir)
    for candidate in (
        Path("/app/prompts"),
        Path(__file__).resolve().parents[3] / "prompts",
    ):
        if candidate.is_dir():
            return candidate
    return Path("/app/prompts")


def load_prompt(name: str, fallback: str = "", **variables: object) -> str:
    """Load an editable prompt template from `prompts/<name>.md` and substitute `{{var}}`."""
    pdir = _find_prompts_dir()
    path = pdir / f"{name}.md"
    if path.is_file():
        lines = [
            line
            for line in path.read_text(encoding="utf-8").splitlines()
            if not line.lstrip().startswith("#")
        ]
        template = "\n".join(lines).strip()
    else:
        template = fallback

    for key, val in variables.items():
        template = template.replace(f"{{{{{key}}}}}", str(val if val is not None else ""))
    return template
