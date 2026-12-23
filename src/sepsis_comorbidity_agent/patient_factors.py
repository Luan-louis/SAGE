"""Canonical patient-factor keys and UI alias mapping.

The Streamlit prototype historically submitted ``elderly``, while
``configs/rules.yaml`` stores the escalation rule under ``frailty_elderly``.
This module maps UI values onto the canonical rule keys with an explicit
dictionary. Matching in the rule engine then uses exact canonical keys only.
"""
from __future__ import annotations

from typing import Iterable

# Canonical keys as they appear in configs/rules.yaml patient_factor_rules.
CANONICAL_PATIENT_FACTORS: tuple[str, ...] = (
    "frailty_elderly",
    "severe_liver_impairment",
    "severe_renal_impairment",
    "immunocompromised_host",
    "pregnancy",
    "pediatric",
)

# Explicit UI / historical aliases → canonical rule key.
UI_TO_CANONICAL_FACTOR: dict[str, str] = {
    "elderly": "frailty_elderly",
    "frailty_elderly": "frailty_elderly",
    "frailty": "frailty_elderly",
    "severe_liver_impairment": "severe_liver_impairment",
    "severe_renal_impairment": "severe_renal_impairment",
    "immunocompromised_host": "immunocompromised_host",
    "immunocompromised": "immunocompromised_host",
    "pregnancy": "pregnancy",
    "pediatric": "pediatric",
}

# Demo UI exposes all six rule-library factors. Pregnancy and pediatric are
# clinically narrower populations; they remain available so the rule library
# is not silently incomplete, with on-screen notes about their limited scope.
DEMO_UI_FACTORS: tuple[str, ...] = CANONICAL_PATIENT_FACTORS

FACTOR_LABELS_EN: dict[str, str] = {
    "frailty_elderly": "Frailty / elderly (≥75 years)",
    "severe_liver_impairment": "Severe liver impairment",
    "severe_renal_impairment": "Severe renal impairment",
    "immunocompromised_host": "Immunocompromised host",
    "pregnancy": "Pregnancy",
    "pediatric": "Pediatric",
}

FACTOR_LABELS_ZH: dict[str, str] = {
    "frailty_elderly": "高龄 / 衰弱（≥75 岁）",
    "severe_liver_impairment": "严重肝功能不全",
    "severe_renal_impairment": "严重肾功能不全",
    "immunocompromised_host": "免疫功能低下宿主",
    "pregnancy": "妊娠",
    "pediatric": "儿童",
}


def canonicalize_patient_factor(value: str) -> str | None:
    """Return the canonical rule key for a UI/alias value, or None if unknown."""
    if value is None:
        return None
    key = str(value).strip().lower()
    if not key:
        return None
    return UI_TO_CANONICAL_FACTOR.get(key)


def canonicalize_patient_factors(values: Iterable[str] | None) -> list[str]:
    """Map a list of UI/alias factors onto unique canonical rule keys.

    Unknown values are preserved in lowercase so callers can still audit them,
    but they will not activate a patient-factor rule unless the key matches
    ``patient_factor_rules`` exactly.
    """
    out: list[str] = []
    seen: set[str] = set()
    for raw in values or []:
        mapped = canonicalize_patient_factor(raw)
        key = mapped if mapped is not None else str(raw).strip().lower()
        if not key or key in seen:
            continue
        seen.add(key)
        out.append(key)
    return out
