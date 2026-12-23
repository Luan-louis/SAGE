from __future__ import annotations

from pathlib import Path

import pytest

from sepsis_comorbidity_agent.risk_rules import RuleEngineConfig, assess, load_rules
from sepsis_comorbidity_agent.schemas import EntityA, EntityB, RiskLevel


ROOT = Path(__file__).resolve().parents[1]


def _config(*, patient_rule: dict, main_severity: str = "medium") -> RuleEngineConfig:
    return RuleEngineConfig(
        risk_levels={"high": 3, "medium": 2, "low": 1, "unknown": 0},
        defaults={"no_match_risk_level": "unknown"},
        rules=[{
            "id": "main_rule",
            "severity": main_severity,
            "risk_type": "test",
            "entity_a_flags": ["main_a"],
            "entity_b_flags": ["main_b"],
        }],
        patient_factor_rules={"factor": patient_rule},
        escalation_logic={"patient_factor_escalation": "increase_by_one_level_if_matched"},
    )


def _entities(a_flags: list[str], b_flags: list[str]) -> tuple[EntityA, EntityB]:
    return (
        EntityA(sepsis_focus_id="sf_test", primary_name="Focus", flags=a_flags),
        EntityB(entity_b_id="cm_test", primary_name="Comorbidity", flags=b_flags),
    )


def test_patient_factor_escalates_when_both_sides_match() -> None:
    config = _config(patient_rule={
        "severity": "high",
        "entity_a_flags": ["pf_a"],
        "entity_b_flags": ["pf_b"],
    })
    entity_a, entity_b = _entities(["main_a", "pf_a"], ["main_b", "pf_b"])

    result = assess(entity_a, entity_b, ["factor"], config=config)

    assert result.risk_level == RiskLevel.HIGH
    assert result.confidence_score == 0.5
    assert result.signals[-1].rule_id == "patient_factor_escalation"


@pytest.mark.parametrize(
    ("a_flags", "b_flags"),
    [
        (["main_a"], ["main_b", "pf_b"]),
        (["main_a", "pf_a"], ["main_b"]),
    ],
)
def test_patient_factor_does_not_escalate_when_a_side_or_b_side_mismatches(
    a_flags: list[str], b_flags: list[str]
) -> None:
    config = _config(patient_rule={
        "severity": "high",
        "entity_a_flags": ["pf_a"],
        "entity_b_flags": ["pf_b"],
    })
    entity_a, entity_b = _entities(a_flags, b_flags)

    result = assess(entity_a, entity_b, ["factor"], config=config)

    assert result.risk_level == RiskLevel.MEDIUM
    assert all(signal.rule_id != "patient_factor_escalation" for signal in result.signals)


def test_patient_factor_requires_activation() -> None:
    config = _config(patient_rule={
        "severity": "high",
        "entity_a_flags": ["pf_a"],
        "entity_b_flags": ["pf_b"],
    })
    entity_a, entity_b = _entities(["main_a", "pf_a"], ["main_b", "pf_b"])

    result = assess(entity_a, entity_b, [], config=config)

    assert result.risk_level == RiskLevel.MEDIUM


def test_empty_side_is_an_intentional_wildcard() -> None:
    config = _config(patient_rule={
        "severity": "high",
        "entity_a_flags": [],
        "entity_b_flags": ["pf_b"],
    })
    entity_a, entity_b = _entities(["main_a"], ["main_b", "pf_b"])

    result = assess(entity_a, entity_b, ["factor"], config=config)

    assert result.risk_level == RiskLevel.HIGH


def test_patient_factor_does_not_create_risk_without_main_rule() -> None:
    config = _config(patient_rule={
        "severity": "high",
        "entity_a_flags": ["pf_a"],
        "entity_b_flags": ["pf_b"],
    })
    entity_a, entity_b = _entities(["pf_a"], ["pf_b"])

    result = assess(entity_a, entity_b, ["factor"], config=config)

    assert result.risk_level == RiskLevel.UNKNOWN
    assert result.signals == []


def test_escalation_is_capped_at_high() -> None:
    config = _config(
        main_severity="high",
        patient_rule={
            "severity": "high",
            "entity_a_flags": ["pf_a"],
            "entity_b_flags": ["pf_b"],
        },
    )
    entity_a, entity_b = _entities(["main_a", "pf_a"], ["main_b", "pf_b"])

    result = assess(entity_a, entity_b, ["factor"], config=config)

    assert result.risk_level == RiskLevel.HIGH


def test_real_configuration_uses_canonical_patient_factor_fields() -> None:
    config = load_rules(ROOT / "configs" / "rules.yaml")

    assert config.patient_factor_rules
    for rule in config.patient_factor_rules.values():
        assert "matching_entity_a_flags" not in rule
        assert "matching_entity_b_flags" not in rule
        assert "entity_a_flags" in rule
        assert "entity_b_flags" in rule


def test_unknown_patient_factor_field_fails_closed(tmp_path: Path) -> None:
    config_path = tmp_path / "rules.yaml"
    config_path.write_text(
        """
risk_levels: {high: 3, medium: 2, low: 1, unknown: 0}
defaults: {no_match_risk_level: unknown}
rules: []
patient_factor_rules:
  factor:
    severity: high
    matching_entity_a_flags: [pf_a]
    entity_b_flags: [pf_b]
escalation_logic: {}
""".strip(),
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="unknown fields"):
        load_rules(config_path)
