from __future__ import annotations

from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field


class RiskLevel(StrEnum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    UNKNOWN = "unknown"


RISK_ORDER: dict[RiskLevel, int] = {
    RiskLevel.UNKNOWN: 0,
    RiskLevel.LOW: 1,
    RiskLevel.MEDIUM: 2,
    RiskLevel.HIGH: 3,
}


class EntityA(BaseModel):
    """Entity A registry record.

    For this project: Sepsis infection focus (Disease × Comorbidity archetype).
    Original TongYuan template was food-specific; fields below cover sepsis focus
    semantics. The rule engine only depends on `flags` (mechanism tags).
    """
    # Support both naming conventions: scaffold used entity_a_id; CSV uses sepsis_focus_id
    sepsis_focus_id: str = ""
    entity_a_id: str = ""  # alias for cross-archetype compatibility
    primary_name: str = ""
    aliases: list[str] = Field(default_factory=list)
    category: str = ""

    # Sepsis-focus-specific fields
    source_control_difficulty: str = ""  # low / medium / high / very_high
    typical_severity: str = ""  # low_moderate / moderate / moderate_high / high / very_high
    common_pathogens: list[str] = Field(default_factory=list)
    icd10_prefixes: list[str] = Field(default_factory=list)
    mimic_pct: float = 0.0  # prevalence in MIMIC-IV sepsis cohort (%)

    # Legacy / generic
    active_mechanisms: list[str] = Field(default_factory=list)
    flags: list[str] = Field(default_factory=list)
    evidence_sources: list[str] = Field(default_factory=list)
    extra: dict[str, Any] = Field(default_factory=dict)

    def __init__(self, **data):
        # If sepsis_focus_id provided but entity_a_id not, mirror it
        sfid = data.get("sepsis_focus_id", "")
        if sfid and not data.get("entity_a_id"):
            data["entity_a_id"] = sfid
        # Auto-parse semicolon-separated list fields from CSV strings
        for list_field in ("aliases", "common_pathogens", "icd10_prefixes",
                           "active_mechanisms", "flags", "evidence_sources"):
            v = data.get(list_field)
            if isinstance(v, str):
                data[list_field] = [s.strip() for s in v.split(";") if s.strip()]
        # Parse mimic_pct
        mp = data.get("mimic_pct")
        if isinstance(mp, str):
            try:
                data["mimic_pct"] = float(mp)
            except ValueError:
                data["mimic_pct"] = 0.0
        super().__init__(**data)


class EntityB(BaseModel):
    """Entity B registry record.

    For this project: Comorbidity (Disease × Comorbidity archetype).
    Original TongYuan template was drug-specific; fields below cover both
    comorbidity semantics (primary) and legacy drug semantics (optional).
    The rule engine only depends on `flags` (mechanism tags) — same as EntityA.
    """
    entity_b_id: str
    primary_name: str = ""  # was: generic_name
    aliases: list[str] = Field(default_factory=list)

    # Comorbidity-specific fields (Disease × Comorbidity archetype)
    comorbidity_category: str = ""  # cardiac / renal / pulmonary / hepatic / neuro / ...
    charlson_weight: int | None = None  # Charlson Comorbidity Index weight (1-6); None = not in CCI
    elixhauser_flag: str = ""  # "Yes" / "No" / "" — appears in Elixhauser comorbidity measure
    icd10_prefixes: list[str] = Field(default_factory=list)
    affects_organ: str = ""  # primary organ system affected
    key_clinical_concern: str = ""  # one-sentence summary of why this matters in sepsis

    # Legacy drug-specific fields (kept optional for cross-archetype compatibility)
    drug_class: str = ""
    metabolic_pathways: list[str] = Field(default_factory=list)
    transporter_substrates: list[str] = Field(default_factory=list)
    narrow_therapeutic_index: bool = False
    label_source: str = ""

    # Shared
    flags: list[str] = Field(default_factory=list)
    evidence_sources: list[str] = Field(default_factory=list)
    extra: dict[str, Any] = Field(default_factory=dict)

    def __init__(self, **data):
        # Auto-parse semicolon-separated list fields from CSV strings
        for list_field in ("aliases", "icd10_prefixes", "metabolic_pathways",
                           "transporter_substrates", "flags", "evidence_sources"):
            v = data.get(list_field)
            if isinstance(v, str):
                data[list_field] = [s.strip() for s in v.split(";") if s.strip()]
        # Parse charlson_weight (may be empty string for Elixhauser-only comorbidities)
        cw = data.get("charlson_weight")
        if isinstance(cw, str):
            data["charlson_weight"] = int(cw) if cw.strip() else None
        # Parse mimic_pct_in_sepsis if present (stored in extra)
        if "mimic_pct_in_sepsis" in data:
            mp = data.pop("mimic_pct_in_sepsis")
            try:
                data.setdefault("extra", {})["mimic_pct_in_sepsis"] = float(mp)
            except (ValueError, TypeError):
                pass
        super().__init__(**data)


class PatientFactors(BaseModel):
    factors: list[str] = Field(default_factory=list)


class InteractionCase(BaseModel):
    case_id: str
    entity_a: str
    entity_b: str
    patient_factors: list[str] = Field(default_factory=list)
    gold_risk_level: RiskLevel | None = None
    risk_type: list[str] = Field(default_factory=list)
    notes: str = ""


class EvidenceChunk(BaseModel):
    evidence_id: str
    title: str
    source: str
    source_type: str
    evidence_level: str = ""
    evidence_relation: str = ""
    source_locator: str = ""
    citation_hint: str = ""
    pmid: str = ""
    doi: str = ""
    verification_status: str = ""
    source_quality_rank: str = ""
    entities_a: list[str] = Field(default_factory=list)
    entities_b: list[str] = Field(default_factory=list)
    risk_types: list[str] = Field(default_factory=list)
    text: str
    url: str = ""
    weight: int = 1


class RiskSignal(BaseModel):
    rule_id: str
    risk_level: RiskLevel
    risk_type: str
    rationale: str
    recommendation: str
    matched_terms: dict[str, list[str]] = Field(default_factory=dict)


class RiskAssessment(BaseModel):
    risk_level: RiskLevel
    risk_types: list[str] = Field(default_factory=list)
    signals: list[RiskSignal] = Field(default_factory=list)
    confidence: str = "low"
    confidence_score: float = 0.0


class SafetyReport(BaseModel):
    case_id: str
    entity_a: str
    entity_b: str
    patient_factors: list[str] = Field(default_factory=list)
    risk_assessment: RiskAssessment
    evidence: list[EvidenceChunk] = Field(default_factory=list)
    report_text: str
    context_char_count: int = 0
    metadata: dict[str, Any] = Field(default_factory=dict)
