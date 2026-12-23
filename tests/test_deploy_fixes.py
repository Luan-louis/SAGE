"""Regression tests for public-demo engineering fixes."""
from __future__ import annotations

import os
from pathlib import Path

import pytest

from sepsis_comorbidity_agent.evidence_store import EvidenceStore
from sepsis_comorbidity_agent.naive_rag import naive_rag_retrieve
from sepsis_comorbidity_agent.normalize import (
    load_entity_a_registry,
    load_entity_b_registry,
    resolve_entity_a,
    resolve_entity_b,
)
from sepsis_comorbidity_agent.paths import EVIDENCE_PATH, ROOT, RULES_PATH
from sepsis_comorbidity_agent.patient_factors import canonicalize_patient_factors
from sepsis_comorbidity_agent.risk_rules import assess, load_rules
from sepsis_comorbidity_agent.safety_agent import SafetyAgent, SafetyAgentConfig
from sepsis_comorbidity_agent.schemas import RiskLevel


def test_elderly_alias_maps_to_frailty_elderly() -> None:
    assert canonicalize_patient_factors(["elderly"]) == ["frailty_elderly"]
    ea = load_entity_a_registry()["sf001"]
    eb = load_entity_b_registry()["cm040"]
    without = assess(ea, eb, [])
    with_alias = assess(ea, eb, ["elderly"])
    with_canonical = assess(ea, eb, ["frailty_elderly"])
    assert with_alias.risk_level == with_canonical.risk_level
    if without.signals:
        assert with_canonical.risk_level.value in {"medium", "high"}
        assert any(sig.rule_id == "patient_factor_escalation" for sig in with_canonical.signals)
        assert with_alias.risk_level != without.risk_level or without.risk_level == RiskLevel.HIGH


def test_unmapped_elderly_does_not_rely_on_substring() -> None:
    # Canonicalization is explicit; a random string containing "elderly"
    # must not activate frailty_elderly.
    ea = load_entity_a_registry()["sf001"]
    eb = load_entity_b_registry()["cm040"]
    baseline = assess(ea, eb, [])
    weird = assess(ea, eb, ["not_elderly_factor"])
    assert weird.risk_level == baseline.risk_level


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("社区获得性肺炎", "sf001"),
        ("复杂性尿路感染", "sf017"),
        ("sf001", "sf001"),
        ("CAP", "sf001"),
        ("Pneumonia (community-acquired)", "sf001"),
    ],
)
def test_chinese_and_alias_focus_resolution(query: str, expected: str) -> None:
    assert resolve_entity_a(query).entity_a_id == expected


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("中重度肝病", "cm006"),
        ("慢性肾脏病", "cm002"),
        ("CKD", "cm002"),
        ("充血性心力衰竭", "cm001"),
        ("cm006", "cm006"),
    ],
)
def test_chinese_and_alias_comorbidity_resolution(query: str, expected: str) -> None:
    record = resolve_entity_b(query)
    assert record.entity_b_id == expected


def test_load_rules_and_evidence_from_foreign_cwd(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    config = load_rules()
    assert config.rules
    store = EvidenceStore()
    assert store.chunks
    retrieved = naive_rag_retrieve(
        load_entity_a_registry()["sf001"],
        load_entity_b_registry()["cm002"],
        [],
        top_k=5,
    )
    assert retrieved
    assert RULES_PATH.is_absolute()
    assert EVIDENCE_PATH.is_absolute()
    assert ROOT.exists()


def test_offline_report_evidence_matches_bm25() -> None:
    agent = SafetyAgent(
        EvidenceStore(),
        config=SafetyAgentConfig(use_llm_arbiter=False, use_lightrag=False, top_k_evidence=5),
    )
    report = agent.evaluate("sf001", "cm002", ["elderly"], top_k=5)
    retrieved = naive_rag_retrieve(
        load_entity_a_registry()["sf001"],
        load_entity_b_registry()["cm002"],
        ["frailty_elderly"],
        top_k=5,
    )
    bm25_ids = [chunk.get("evidence_id") for _score, chunk in retrieved]
    report_ids = [item.evidence_id for item in report.evidence]
    assert report_ids == bm25_ids
    assert report.metadata["retrieval_backend"] == "bm25"
    assert report.metadata["evidence_ids"] == report_ids
    assert report.patient_factors == ["frailty_elderly"]


def test_multiple_patient_factors_and_unknown() -> None:
    agent = SafetyAgent(config=SafetyAgentConfig(use_llm_arbiter=False, top_k_evidence=5))
    unknown = agent.evaluate("sf023", "cm022", [])
    assert unknown.risk_assessment.risk_level == RiskLevel.UNKNOWN
    combined = agent.evaluate(
        "sf001",
        "cm002",
        ["elderly", "severe_renal_impairment", "immunocompromised_host"],
    )
    assert combined.risk_assessment.risk_level in {RiskLevel.HIGH, RiskLevel.MEDIUM, RiskLevel.LOW, RiskLevel.UNKNOWN}
    assert combined.patient_factors == [
        "frailty_elderly",
        "severe_renal_impairment",
        "immunocompromised_host",
    ]


def test_high_medium_unknown_demo_pairs() -> None:
    agent = SafetyAgent(config=SafetyAgentConfig(use_llm_arbiter=False, top_k_evidence=5))
    high = agent.evaluate("sf017", "cm006", ["severe_liver_impairment"])
    medium = agent.evaluate("sf001", "cm003", [])
    unknown = agent.evaluate("sf023", "cm022", [])
    assert high.risk_assessment.risk_level == RiskLevel.HIGH
    assert medium.risk_assessment.risk_level == RiskLevel.MEDIUM
    assert unknown.risk_assessment.risk_level == RiskLevel.UNKNOWN


def test_low_risk_fixture_when_library_has_no_low_rules() -> None:
    from sepsis_comorbidity_agent.risk_rules import RuleEngineConfig
    from sepsis_comorbidity_agent.schemas import EntityA, EntityB

    config = RuleEngineConfig(
        risk_levels={"high": 3, "medium": 2, "low": 1, "unknown": 0},
        defaults={"no_match_risk_level": "unknown"},
        rules=[{
            "id": "fixture_low",
            "severity": "low",
            "risk_type": "test",
            "entity_a_flags": ["low_a"],
            "entity_b_flags": ["low_b"],
        }],
        patient_factor_rules={},
        escalation_logic={},
    )
    result = assess(
        EntityA(sepsis_focus_id="sf_low", primary_name="Focus", flags=["low_a"]),
        EntityB(entity_b_id="cm_low", primary_name="Comorbidity", flags=["low_b"]),
        [],
        config=config,
    )
    assert result.risk_level == RiskLevel.LOW


def test_unknown_entity_raises_clean_error() -> None:
    with pytest.raises(KeyError):
        resolve_entity_a("")
    with pytest.raises(KeyError):
        resolve_entity_b("not-a-real-comorbidity")


def test_missing_rules_file_fails_closed(tmp_path: Path) -> None:
    missing = tmp_path / "no_rules.yaml"
    with pytest.raises(FileNotFoundError, match="not available"):
        load_rules(missing)
