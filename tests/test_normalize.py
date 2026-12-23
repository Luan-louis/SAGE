"""Registry loading and bilingual entity resolution."""
from __future__ import annotations

from sepsis_comorbidity_agent.normalize import (
    load_entity_a_registry,
    load_entity_b_registry,
    load_zh_names,
    resolve_entity_a,
    resolve_entity_b,
    search_entities_a,
    search_entities_b,
)


def test_registries_have_expected_sizes() -> None:
    assert len(load_entity_a_registry()) == 30
    assert len(load_entity_b_registry()) == 40


def test_zh_map_covers_all_entities() -> None:
    names = load_zh_names()
    for key in load_entity_a_registry():
        assert key in names
    for key in load_entity_b_registry():
        assert key in names


def test_search_chinese_partial_names() -> None:
    a_hits = [key for key, _ in search_entities_a("肺炎")]
    b_hits = [key for key, _ in search_entities_b("糖尿病")]
    assert "sf001" in a_hits
    assert "cm004" in b_hits or "cm005" in b_hits
    assert resolve_entity_a("吸入性肺炎").entity_a_id == "sf002"
    assert resolve_entity_b("COPD").entity_b_id == "cm003"
    liver_hits = [key for key, _ in search_entities_b("肝硬化")]
    assert "cm006" in liver_hits
    assert "cm007" in liver_hits
