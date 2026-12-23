"""Offline smoke test over the full 30 × 40 pair space."""
from __future__ import annotations

from collections import Counter

from sepsis_comorbidity_agent.normalize import load_entity_a_registry, load_entity_b_registry
from sepsis_comorbidity_agent.risk_rules import assess
from sepsis_comorbidity_agent.schemas import RiskLevel


VALID = {level.value for level in RiskLevel}


def test_all_1200_pairs_return_legal_risk() -> None:
    a_reg = load_entity_a_registry()
    b_reg = load_entity_b_registry()
    assert len(a_reg) == 30
    assert len(b_reg) == 40
    counts: Counter[str] = Counter()
    matched = 0
    for ea in a_reg.values():
        for eb in b_reg.values():
            result = assess(ea, eb, [])
            assert result.risk_level.value in VALID
            counts[result.risk_level.value] += 1
            if result.signals:
                matched += 1
                assert result.risk_level != RiskLevel.UNKNOWN
            else:
                assert result.risk_level == RiskLevel.UNKNOWN
    assert sum(counts.values()) == 1200
    assert matched == 1200 - counts["unknown"]
    # Frozen P1 coverage after rule-flag corrections: 640/1200 matched.
    assert matched == 640
    assert counts["high"] == 503
    assert counts["medium"] == 137
    assert counts["low"] == 0
