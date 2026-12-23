"""Local evidence library loading."""
from __future__ import annotations

from sepsis_comorbidity_agent.evidence_store import EvidenceStore
from sepsis_comorbidity_agent.normalize import load_entity_a_registry, load_entity_b_registry


def test_evidence_store_loads_seed_chunks() -> None:
    store = EvidenceStore()
    assert len(store.chunks) >= 200
    hits = store.search(load_entity_a_registry()["sf001"], load_entity_b_registry()["cm002"], top_k=5)
    assert hits
    assert all(item.evidence_id for item in hits)
