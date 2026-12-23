"""Rule engine for sepsis × comorbidity contraindication screening.

Loads rules from configs/rules.yaml, applies them to (EntityA, EntityB, patient_factors)
combinations via flag matching, and returns a RiskAssessment with traceable RiskSignals.

Core design:
- Each rule has `entity_a_flags` and `entity_b_flags` (lists); a rule matches when
  ANY of its A-flags is in EntityA.flags AND ANY of its B-flags is in EntityB.flags.
  Empty flag list on either side = wildcard (matches all).
- Patient-factor escalation rules: after main rules fire, if any patient factor rule
  matches, escalate the resulting severity by one level (low→medium→high, cap at high).
- All matching is set-intersection on lowercase flag strings for robustness.

See docs/rule_rationale.md for literature justification per rule.
"""
from __future__ import annotations

from pathlib import Path
from typing import Iterable

import yaml
from pydantic import BaseModel

from .patient_factors import canonicalize_patient_factors
from .paths import RULES_PATH, resolve_path
from .schemas import (
    EntityA, EntityB, RiskAssessment, RiskLevel, RiskSignal, RISK_ORDER,
)

# Reverse mapping for escalation
_LEVEL_UP: dict[RiskLevel, RiskLevel] = {
    RiskLevel.UNKNOWN: RiskLevel.LOW,
    RiskLevel.LOW: RiskLevel.MEDIUM,
    RiskLevel.MEDIUM: RiskLevel.HIGH,
    RiskLevel.HIGH: RiskLevel.HIGH,  # cap
}


class RuleEngineConfig(BaseModel):
    """Parsed rules.yaml structure."""
    risk_levels: dict[str, int]
    defaults: dict
    rules: list[dict]
    patient_factor_rules: dict[str, dict]
    escalation_logic: dict


_PATIENT_FACTOR_FIELDS = {
    "severity",
    "entity_a_flags",
    "entity_b_flags",
    "rationale",
    "recommendation",
    "citations",
}


def _validate_patient_factor_rules(rules: dict[str, dict]) -> None:
    """Reject malformed patient-factor rules instead of treating typos as wildcards."""
    for name, rule in rules.items():
        unknown = set(rule) - _PATIENT_FACTOR_FIELDS
        if unknown:
            fields = ", ".join(sorted(unknown))
            raise ValueError(f"Patient-factor rule {name!r} has unknown fields: {fields}")
        for field in ("entity_a_flags", "entity_b_flags"):
            value = rule.get(field, [])
            if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
                raise ValueError(f"Patient-factor rule {name!r} field {field!r} must be a list of strings")


def load_rules(config_path: str | Path = RULES_PATH) -> RuleEngineConfig:
    """Load and parse rules.yaml."""
    config_path = resolve_path(config_path, RULES_PATH)
    if not config_path.exists():
        raise FileNotFoundError("Rules configuration is not available.")
    with open(config_path, encoding="utf-8") as f:
        raw = yaml.safe_load(f)
    patient_factor_rules = raw.get("patient_factor_rules", {})
    _validate_patient_factor_rules(patient_factor_rules)
    return RuleEngineConfig(
        risk_levels=raw.get("risk_levels", {"high": 3, "medium": 2, "low": 1, "unknown": 0}),
        defaults=raw.get("defaults", {}),
        rules=raw.get("rules", []),
        patient_factor_rules=patient_factor_rules,
        escalation_logic=raw.get("escalation_logic", {}),
    )


def _norm_flags(flags: Iterable[str]) -> set[str]:
    """Normalize flags to lowercase set."""
    return {f.lower().strip() for f in flags if f and f.strip()}


def _rule_matches(rule: dict, ea_flags: set[str], eb_flags: set[str]) -> bool:
    """A rule matches when (A-side) AND (B-side) flag intersections are both non-empty.

    Empty rule flag list on one side = wildcard (matches all on that side).
    """
    rule_a = _norm_flags(rule.get("entity_a_flags") or [])
    rule_b = _norm_flags(rule.get("entity_b_flags") or [])
    a_match = rule_a.isdisjoint(ea_flags) if rule_a else False
    # Wildcard semantics: if rule has no A-flags, match all A
    a_ok = (not rule_a) or (not rule_a.isdisjoint(ea_flags))
    b_ok = (not rule_b) or (not rule_b.isdisjoint(eb_flags))
    return a_ok and b_ok


def _patient_factor_matches(
    pf_rule: dict, ea_flags: set[str], eb_flags: set[str]
) -> bool:
    """Patient factor rule matches when its A/B flag condition is satisfied.
    The factor-name activation check is performed by the caller (the key in
    patient_factor_rules is the factor name; caller verifies it's in patient_factors).
    """
    return _rule_matches(pf_rule, ea_flags, eb_flags)


def assess(
    entity_a: EntityA,
    entity_b: EntityB,
    patient_factors: list[str] | None = None,
    config: RuleEngineConfig | None = None,
    config_path: str | Path = RULES_PATH,
) -> RiskAssessment:
    """Run rule engine on (entity_a, entity_b, patient_factors).

    Returns a RiskAssessment with:
      - max severity across all matched rules
      - list of RiskSignal (one per matched rule) for traceability
      - confidence score (0-1) based on number of supporting rules + evidence level
    """
    if config is None:
        config = load_rules(config_path)

    ea_flags = _norm_flags(entity_a.flags)
    eb_flags = _norm_flags(entity_b.flags)
    pf_set = _norm_flags(canonicalize_patient_factors(patient_factors))

    # --- Main rule matching ---
    matched_signals: list[RiskSignal] = []
    matched_risk_types: set[str] = set()
    for rule in config.rules:
        if not _rule_matches(rule, ea_flags, eb_flags):
            continue
        try:
            level = RiskLevel(rule["severity"])
        except (KeyError, ValueError):
            level = RiskLevel.UNKNOWN
        matched_signals.append(RiskSignal(
            rule_id=rule["id"],
            risk_level=level,
            risk_type=rule.get("risk_type", "unknown"),
            rationale=rule.get("rationale", "").strip(),
            recommendation=rule.get("recommendation", "").strip(),
            matched_terms={
                "entity_a_flags_matched": sorted(ea_flags & _norm_flags(rule.get("entity_a_flags") or [])),
                "entity_b_flags_matched": sorted(eb_flags & _norm_flags(rule.get("entity_b_flags") or [])),
            },
        ))
        matched_risk_types.add(rule.get("risk_type", "unknown"))

    if not matched_signals:
        return RiskAssessment(
            risk_level=RiskLevel(config.defaults.get("no_match_risk_level", "unknown")),
            risk_types=[],
            signals=[],
            confidence="low",
            confidence_score=0.0,
        )

    # --- Aggregate severity (take max) ---
    max_level = max(matched_signals, key=lambda s: RISK_ORDER[s.risk_level]).risk_level

    # --- Patient factor escalation ---
    pf_matched: list[str] = []
    for pf_name, pf_rule in config.patient_factor_rules.items():
        # Activate only on an exact canonical key. UI aliases such as
        # ``elderly`` are mapped to ``frailty_elderly`` before this check.
        pf_name_norm = pf_name.lower()
        factor_active = pf_name_norm in pf_set
        if not factor_active:
            continue
        if _patient_factor_matches(pf_rule, ea_flags, eb_flags):
            pf_matched.append(pf_name)

    if pf_matched and config.escalation_logic.get("patient_factor_escalation") == "increase_by_one_level_if_matched":
        max_level = _LEVEL_UP.get(max_level, max_level)

    # --- Confidence scoring ---
    # Heuristic: more matched rules + higher severity → higher confidence
    n_signals = len(matched_signals)
    has_high = any(s.risk_level == RiskLevel.HIGH for s in matched_signals)
    if n_signals >= 3 and has_high:
        confidence, conf_score = "high", 0.85
    elif n_signals >= 2:
        confidence, conf_score = "medium", 0.65
    else:
        confidence, conf_score = "low", 0.40
    if pf_matched:
        # Patient factor corroboration increases confidence
        conf_score = min(1.0, conf_score + 0.10)
        confidence = "high" if conf_score >= 0.75 else confidence

    # Tag patient-factor info into signals (as a synthetic signal for traceability)
    if pf_matched:
        matched_signals.append(RiskSignal(
            rule_id="patient_factor_escalation",
            risk_level=max_level,
            risk_type="patient_factor",
            rationale=f"Patient factors present escalate severity: {', '.join(pf_matched)}",
            recommendation="Apply patient-factor-specific adjustments to treatment plan.",
            matched_terms={"patient_factors": pf_matched},
        ))

    return RiskAssessment(
        risk_level=max_level,
        risk_types=sorted(matched_risk_types),
        signals=matched_signals,
        confidence=confidence,
        confidence_score=round(conf_score, 3),
    )


def assess_many(
    entity_a_list: list[EntityA],
    entity_b_list: list[EntityB],
    patient_factors: list[str] | None = None,
    config: RuleEngineConfig | None = None,
    config_path: str | Path = RULES_PATH,
) -> list[dict]:
    """Convenience: assess all A × B combinations. Returns list of dicts for CSV/JSONL export."""
    if config is None:
        config = load_rules(config_path)
    out = []
    for ea in entity_a_list:
        for eb in entity_b_list:
            ra = assess(ea, eb, patient_factors, config=config, config_path=config_path)
            out.append({
                "entity_a_id": ea.sepsis_focus_id or ea.entity_a_id,
                "entity_a_name": ea.primary_name,
                "entity_b_id": eb.entity_b_id,
                "entity_b_name": eb.primary_name,
                "risk_level": ra.risk_level.value,
                "risk_types": "|".join(ra.risk_types),
                "n_signals": len(ra.signals),
                "rule_ids": "|".join(s.rule_id for s in ra.signals),
                "confidence": ra.confidence,
                "confidence_score": ra.confidence_score,
            })
    return out
