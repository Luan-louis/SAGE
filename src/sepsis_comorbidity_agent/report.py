"""Report assembly helpers for SAGE demo outputs."""
from __future__ import annotations

from .schemas import EntityA, EntityB, EvidenceChunk, RiskAssessment


def build_report_text(
    entity_a: EntityA,
    entity_b: EntityB,
    patient_factors: list[str],
    risk: RiskAssessment,
    evidence: list[EvidenceChunk],
    arbiter_note: str = "Deterministic offline arbiter: final risk follows the rule engine and retrieved evidence trace.",
) -> str:
    """Build a stable markdown clinical decision-support report."""
    level = risk.risk_level.value.upper()
    mechanisms = ", ".join(risk.risk_types) if risk.risk_types else "not specified"
    lines = [
        f"# SAGE risk assessment report",
        "",
        f"**Final risk level:** {level}",
        f"**Sepsis focus:** {entity_a.entity_a_id or entity_a.sepsis_focus_id} — {entity_a.primary_name}",
        f"**Comorbidity:** {entity_b.entity_b_id} — {entity_b.primary_name}",
        f"**Patient factors:** {', '.join(patient_factors) if patient_factors else 'none'}",
        f"**Mechanism(s):** {mechanisms}",
        f"**Rule confidence index (not a clinical probability):** {risk.confidence} ({risk.confidence_score:.0%})",
        "",
        "## Rule engine trace",
    ]
    if risk.signals:
        for sig in risk.signals:
            lines += [
                f"- **{sig.rule_id}** [{sig.risk_level.value.upper()}] — {sig.risk_type}",
                f"  - Rationale: {sig.rationale}",
                f"  - Recommendation: {sig.recommendation}",
            ]
    else:
        lines.append("- No deterministic rule fired; SAGE reports LOW/UNKNOWN unless evidence supports escalation.")
    lines += ["", "## Retrieved evidence"]
    if evidence:
        for ev in evidence[:8]:
            locator = ev.doi or ev.pmid or ev.source_locator or ev.url
            lines.append(f"- **{ev.evidence_id}** (Level {ev.evidence_level}) {ev.title} — {locator}")
    else:
        lines.append("- No local evidence chunk retrieved.")
    lines += [
        "",
        "## Arbiter / decision logic",
        arbiter_note,
        "",
        "## Clinical use disclaimer",
        "SAGE is a research demonstration only. It is not a clinically validated diagnostic system and must not be used for real-patient care. Do not enter identifiable patient information.",
    ]
    return "\n".join(lines) + "\n"
