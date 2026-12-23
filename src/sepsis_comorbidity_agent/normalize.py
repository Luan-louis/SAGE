"""Registry loading and entity normalization for SAGE.

The Streamlit/system demo needs a small runtime layer that can load the seeded
sepsis-focus and comorbidity registries and resolve user selections by ID, name,
alias, or Chinese display name. This module intentionally stays local/offline
and does not call any external service.
"""
from __future__ import annotations

import csv
import json
from functools import lru_cache
from pathlib import Path

from .paths import ENTITY_A_CSV, ENTITY_B_CSV, ENTITY_NAMES_ZH_PATH
from .schemas import EntityA, EntityB


def _read_csv(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        raise FileNotFoundError("Entity registry is not available.")
    with path.open("r", encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


@lru_cache(maxsize=1)
def load_zh_names() -> dict[str, str]:
    """Load Chinese display names keyed by entity ID or patient-factor key."""
    if not ENTITY_NAMES_ZH_PATH.exists():
        return {}
    with ENTITY_NAMES_ZH_PATH.open("r", encoding="utf-8") as fh:
        data = json.load(fh)
    if not isinstance(data, dict):
        return {}
    return {str(k): str(v) for k, v in data.items() if str(v).strip()}


@lru_cache(maxsize=1)
def load_entity_a_registry() -> dict[str, EntityA]:
    """Load the sepsis-focus registry keyed by ``entity_a_id``."""
    out: dict[str, EntityA] = {}
    for row in _read_csv(ENTITY_A_CSV):
        record = EntityA(**row)
        key = record.entity_a_id or record.sepsis_focus_id
        if key:
            out[key] = record
    return out


@lru_cache(maxsize=1)
def load_entity_b_registry() -> dict[str, EntityB]:
    """Load the comorbidity registry keyed by ``entity_b_id``."""
    out: dict[str, EntityB] = {}
    for row in _read_csv(ENTITY_B_CSV):
        record = EntityB(**row)
        if record.entity_b_id:
            out[record.entity_b_id] = record
    return out


def clear_cache() -> None:
    """Clear cached registries; used by tests and the Streamlit refresh button."""
    load_entity_a_registry.cache_clear()
    load_entity_b_registry.cache_clear()
    load_zh_names.cache_clear()


def _norm(text: str) -> str:
    return (text or "").strip().lower()


def display_name(entity_id: str, primary_name: str, lang: str = "en") -> str:
    """Return a UI label. Internal computation still uses the canonical ID."""
    if lang == "zh":
        zh = load_zh_names().get(entity_id)
        if zh:
            return f"{entity_id} · {zh}"
    return f"{entity_id} · {primary_name}"


def _zh_candidates(entity_id: str) -> list[str]:
    zh = load_zh_names().get(entity_id, "")
    if not zh:
        return []
    parts = [zh]
    for sep in ("/", "／", "（", "(", "）", ")"):
        expanded: list[str] = []
        for item in parts:
            expanded.extend(p.strip() for p in item.split(sep) if p.strip())
        parts = expanded or parts
    return parts


def _match_query(query: str, candidates: list[str]) -> bool:
    normalized = {_norm(c) for c in candidates if str(c).strip()}
    if query in normalized:
        return True
    # Allow common Chinese/English partial names when they uniquely identify
    # an entity (handled by the caller if multiple hits occur).
    return False


def search_entities_a(query: str, lang: str = "en") -> list[tuple[str, EntityA]]:
    """Search sepsis-focus records by ID, English name, alias, or Chinese name."""
    q = _norm(query)
    hits: list[tuple[str, EntityA]] = []
    for key, record in load_entity_a_registry().items():
        haystack = [
            record.entity_a_id,
            record.sepsis_focus_id,
            record.primary_name,
            *record.aliases,
            load_zh_names().get(key, ""),
            *_zh_candidates(key),
        ]
        blob = " ".join(_norm(item) for item in haystack if item)
        if not q or q in blob:
            hits.append((key, record))
    return hits


def search_entities_b(query: str, lang: str = "en") -> list[tuple[str, EntityB]]:
    """Search comorbidity records by ID, English name, alias, or Chinese name."""
    q = _norm(query)
    hits: list[tuple[str, EntityB]] = []
    for key, record in load_entity_b_registry().items():
        haystack = [
            record.entity_b_id,
            record.primary_name,
            *record.aliases,
            load_zh_names().get(key, ""),
            *_zh_candidates(key),
        ]
        blob = " ".join(_norm(item) for item in haystack if item)
        if not q or q in blob:
            hits.append((key, record))
    return hits


def resolve_entity_a(value: str | EntityA) -> EntityA:
    """Resolve an Entity A record by ID, primary name, alias, or Chinese name."""
    if isinstance(value, EntityA):
        return value
    query = _norm(value)
    if not query:
        raise KeyError("Unknown sepsis focus.")
    reg = load_entity_a_registry()
    if value in reg:
        return reg[value]
    exact: list[EntityA] = []
    partial: list[EntityA] = []
    for record in reg.values():
        entity_id = record.entity_a_id or record.sepsis_focus_id
        candidates = [
            record.entity_a_id,
            record.sepsis_focus_id,
            record.primary_name,
            *record.aliases,
            load_zh_names().get(entity_id, ""),
            *_zh_candidates(entity_id),
        ]
        if _match_query(query, candidates):
            exact.append(record)
            continue
        blob = " ".join(_norm(c) for c in candidates if c)
        if query in blob:
            partial.append(record)
    if len(exact) == 1:
        return exact[0]
    if len(exact) > 1:
        raise KeyError("Sepsis focus name is ambiguous.")
    if len(partial) == 1:
        return partial[0]
    if len(partial) > 1:
        raise KeyError("Sepsis focus name is ambiguous.")
    raise KeyError("Unknown sepsis focus.")


def resolve_entity_b(value: str | EntityB) -> EntityB:
    """Resolve an Entity B record by ID, primary name, alias, or Chinese name."""
    if isinstance(value, EntityB):
        return value
    query = _norm(value)
    if not query:
        raise KeyError("Unknown comorbidity.")
    reg = load_entity_b_registry()
    if value in reg:
        return reg[value]
    exact: list[EntityB] = []
    partial: list[EntityB] = []
    for record in reg.values():
        candidates = [
            record.entity_b_id,
            record.primary_name,
            *record.aliases,
            load_zh_names().get(record.entity_b_id, ""),
            *_zh_candidates(record.entity_b_id),
        ]
        if _match_query(query, candidates):
            exact.append(record)
            continue
        blob = " ".join(_norm(c) for c in candidates if c)
        if query in blob:
            partial.append(record)
    if len(exact) == 1:
        return exact[0]
    if len(exact) > 1:
        raise KeyError("Comorbidity name is ambiguous.")
    if len(partial) == 1:
        return partial[0]
    if len(partial) > 1:
        raise KeyError("Comorbidity name is ambiguous.")
    raise KeyError("Unknown comorbidity.")
