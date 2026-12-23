"""Project-root path resolution for SAGE.

All default data/config paths are anchored to the repository root derived from
this file location, so the app and library work regardless of the process
current working directory.
"""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC_ROOT = ROOT / "src"
RULES_PATH = ROOT / "configs" / "rules.yaml"
PROMPTS_PATH = ROOT / "configs" / "prompts.yaml"
ENTITY_A_CSV = ROOT / "data" / "seed" / "entities_a.csv"
ENTITY_B_CSV = ROOT / "data" / "seed" / "entities_b.csv"
EVIDENCE_PATH = ROOT / "data" / "seed" / "evidence_chunks.jsonl"
ENTITY_NAMES_ZH_PATH = ROOT / "data" / "seed" / "entity_names_zh.json"


def resolve_path(path: str | Path | None, default: Path) -> Path:
    """Resolve a user/config path against the project root when it is relative.

    Absolute paths are returned unchanged. Relative paths are interpreted
    relative to the project root, not the process working directory.
    """
    if path is None or str(path).strip() == "":
        return default
    candidate = Path(path)
    if candidate.is_absolute():
        return candidate
    rooted = (ROOT / candidate).resolve()
    return rooted
