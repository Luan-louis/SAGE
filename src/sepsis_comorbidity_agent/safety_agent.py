"""Safety agent — full_system pipeline for sepsis × comorbidity screening.

Architecture (the proposed system):
    ┌──────────────────────────────────────────────────────────────┐
    │  Input: (EntityA sepsis_focus, EntityB comorbidity, PFs)     │
    │                                                              │
    │  1. Rule Engine ──► RiskAssessment (severity + signals)      │
    │  2. LightRAG retrieval ──► top-k evidence chunks             │
    │  3. LLM Arbiter ──► final risk + report (with citations)     │
    │                                                              │
    │  Output: SafetyReport (risk_level + rationale + citations)   │
    └──────────────────────────────────────────────────────────────┘

This module exposes 4 method entry points for the baseline comparison:
    - assess_pure_llm()       : no rules, no retrieval; LLM answers directly
    - assess_naive_rag()      : BM25 keyword retrieval + LLM
    - assess_lightrag()       : graph retrieval + LLM (no rules)
    - assess_full_system()    : rules + LightRAG + LLM arbiter  ← proposed
"""
from __future__ import annotations

import asyncio
import json
import os
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .llm_client import chat_sync, parse_risk_level, parse_json_response
from .naive_rag import naive_rag_retrieve
from .risk_rules import assess as rule_assess, load_rules, RuleEngineConfig
from .schemas import (
    EntityA, EntityB, EvidenceChunk, PatientFactors,
    RiskAssessment, RiskLevel, RiskSignal, SafetyReport,
    RISK_ORDER,
)
from .evidence_store import EvidenceStore
from .normalize import resolve_entity_a, resolve_entity_b
from .patient_factors import canonicalize_patient_factors
from .paths import EVIDENCE_PATH, RULES_PATH
from .report import build_report_text

# Load .env
from dotenv import load_dotenv
load_dotenv()


# ============================================================
# Shared prompt fragments
# ============================================================
SYSTEM_PROMPT = """You are a clinical decision support assistant for sepsis × comorbidity contraindication screening.
Your task: given a sepsis infection focus (Entity A) and a comorbidity (Entity B), assess the interaction risk
and produce a structured recommendation.

Output the following fields clearly:
  risk_level: HIGH | MEDIUM | LOW | UNKNOWN
  risk_type: one of synergistic_progression | antagonistic_treatment_effect | shared_pathway | symptom_masking | opposing_therapy | additive_mortality
  rationale: 1-3 sentences explaining the clinical reasoning
  recommendation: actionable clinical steps (1-3 bullet points)

Calibration guidance (CRITICAL — balanced screening, not maximal caution):
- HIGH = requires immediate treatment modification (different fluids, different drugs, RRT, surgery) due to a NAMED, PAIR-SPECIFIC, literature-supported contraindication for THIS (focus, comorbidity) pair
- MEDIUM = requires monitoring or dose adjustment but standard sepsis therapy is still appropriate
- LOW = standard sepsis management applies; the comorbidity does not meaningfully change therapy
- UNKNOWN = insufficient literature evidence to make a determination

When the rule engine output is provided (arbiter mode):
- DEFAULT: honor the rule engine's risk_level unless you have a STRONG, NAMED reason to override it.
- rule=HIGH → keep HIGH only if the matched rule's mechanism truly applies to THIS comorbidity phenotype
  (e.g. fluid_intolerant CHF/HFrEF, not mere hypertension; QT/arrhythmia risk, not any cardiac label;
  metastatic poor-prognosis cancer, not non-metastatic solid tumor alone).
- If a rule fired but the comorbidity is only loosely related (HTN, valvular disease without HF,
  non-metastatic cancer, frailty alone without shock/futility context), DOWNGRADE to MEDIUM or LOW
  rather than rubber-stamping HIGH.
- To OVERRIDE rule=UNKNOWN / no rules: default to LOW unless retrieved evidence explicitly names a
  contraindication for THIS pair. Do NOT invent HIGH/MEDIUM from generic background knowledge.
- Do NOT escalate above the rule engine to HIGH unless retrieved evidence names a pair-specific
  treatment modification. Generic "higher mortality" is additive risk, usually MEDIUM not HIGH.

Anti-pattern (CRITICAL — DO NOT DO THIS):
- Rubber-stamping every cardiac or oncologic comorbidity as HIGH.
- Outputting MEDIUM as the default "safe middle ground" without a named monitoring need.
- Using SSC general sepsis care (fluids/antibiotics for all sepsis) as if it were a pair-specific
  contraindication for this comorbidity.
"""

BASELINE_SYSTEM_PROMPT = """You are a general medical language model baseline.
Assess sepsis × comorbidity interaction risk using only the case names and, if provided, plain retrieved text.
You do not have access to SAGE registries, rules, curated flags, Charlson weights, or project-specific calibration.

Output exactly these fields:
  risk_level: HIGH | MEDIUM | LOW | UNKNOWN
  risk_type: synergistic_progression | antagonistic_treatment_effect | shared_pathway | symptom_masking | opposing_therapy | additive_mortality | unknown
  rationale: 1-2 sentences

Use HIGH only when the limited information explicitly supports an immediate treatment-changing contraindication.
If evidence is generic or insufficient, choose MEDIUM, LOW, or UNKNOWN rather than inferring hidden registry knowledge.
"""

LIGHTRAG_BASELINE_SYSTEM_PROMPT = """You are a graph-RAG medical baseline for sepsis × comorbidity interaction screening.
You may use only the minimal case names and the LightRAG graph synthesis supplied in the prompt.
You do not have access to SAGE rules, rule IDs, rule-engine outputs, curated flags, Charlson weights, or registry fields.

Output exactly these fields:
  risk_level: HIGH | MEDIUM | LOW | UNKNOWN
  risk_type: synergistic_progression | antagonistic_treatment_effect | shared_pathway | symptom_masking | opposing_therapy | additive_mortality | unknown
  rationale: 1-2 sentences grounded in the graph synthesis

Intermediate screening calibration (v4c):
- HIGH requires graph-synthesis support for a high-severity, comorbidity-specific mechanism in this sepsis case AND
  a named, actionable management escalation that is not routine sepsis care. A qualifying escalation includes a
  constrained fluid/vasoactive strategy, a contraindicated or avoided drug, a comorbidity-specific broadened
  antimicrobial/antifungal strategy, an organ-support threshold, or an urgent source-control/procedural constraint.
- Direct support may describe sepsis in the named comorbidity phenotype and need not repeat the exact infection-focus
  name. However, the synthesis must make the high-severity mechanism and concrete escalation explicit; do not infer
  either from the disease name alone.
- MEDIUM applies when the synthesis supports increased mortality, severity, immunosuppression, organ dysfunction,
  monitoring, dose adjustment, or a plausible treatment consideration, but lacks an explicit high-severity mechanism
  together with a concrete immediate management change.
- LOW applies when the synthesis is generic, only describes background prevalence or routine sepsis care, or supports
  no meaningful comorbidity-specific change.
- UNKNOWN applies only when the graph synthesis is empty, unrelated, or cannot support even a general interaction assessment.

Do not classify HIGH from mortality, generic infection susceptibility, broad individualized care, routine monitoring,
or standard early antibiotics alone. Do not import rules, registries, curated flags, Charlson weights, or unstated clinical facts.
When support is borderline, choose MEDIUM rather than HIGH; when it is absent but the synthesis is interpretable, choose LOW rather than UNKNOWN.
"""


def _format_case(
    entity_a: EntityA,
    entity_b: EntityB,
    patient_factors: list[str] | None = None,
) -> str:
    """Format rich case description for the proposed system/arbiter."""
    pf_str = ", ".join(patient_factors) if patient_factors else "none"
    return (
        f"Patient: sepsis due to '{entity_a.primary_name}' (category: {entity_a.category}; "
        f"common pathogens: {', '.join(entity_a.common_pathogens[:5] if entity_a.common_pathogens else [])}; "
        f"source control: {entity_a.source_control_difficulty}; severity: {entity_a.typical_severity}).\n"
        f"Comorbidity: '{entity_b.primary_name}' (category: {entity_b.comorbidity_category or 'N/A'}; "
        f"Charlson weight: {entity_b.charlson_weight}; affects organ: {entity_b.affects_organ or 'N/A'}).\n"
        f"Key clinical concern for this comorbidity: {entity_b.key_clinical_concern or 'N/A'}\n"
        f"Patient factors: {pf_str}\n"
    )


def _format_case_minimal(
    entity_a: EntityA,
    entity_b: EntityB,
    patient_factors: list[str] | None = None,
) -> str:
    """Format minimal case description for non-system baselines.

    This intentionally excludes curated registry fields such as flags,
    Charlson weight, organ category, source-control difficulty, and
    key_clinical_concern so pure_llm / naive_rag do not receive SAGE's
    expert registry knowledge.
    """
    pf_str = ", ".join(patient_factors) if patient_factors else "none"
    return (
        f"Sepsis focus: {entity_a.primary_name}.\n"
        f"Comorbidity: {entity_b.primary_name}.\n"
        f"Patient factors: {pf_str}.\n"
    )


def _format_evidence(chunks: list[dict], max_chars: int = 3000) -> str:
    """Format retrieved evidence chunks as context for the LLM."""
    if not chunks:
        return "(no evidence retrieved)"
    out: list[str] = []
    total = 0
    for i, c in enumerate(chunks, 1):
        title = c.get("title", "")[:80]
        text = c.get("text", "")[:400]
        level = c.get("evidence_level", "?")
        doi = c.get("doi", "")
        pmid = c.get("pmid", "")
        block = f"[{i}] (Level {level}) {title}\n    {text}\n    [DOI:{doi} PMID:{pmid}]\n"
        if total + len(block) > max_chars:
            break
        out.append(block)
        total += len(block)
    return "\n".join(out)


# ============================================================
# Method 1: pure_llm baseline
# ============================================================
def assess_pure_llm(
    entity_a: EntityA,
    entity_b: EntityB,
    patient_factors: list[str] | None = None,
    seed: int = 42,
) -> dict[str, Any]:
    """Baseline 1: no retrieval, no rules; LLM answers directly."""
    case = _format_case_minimal(entity_a, entity_b, patient_factors)
    prompt = (
        f"{case}\n"
        f"Based ONLY on the names above and your general medical knowledge, "
        f"assess the sepsis × comorbidity interaction risk. Do not assume curated registry fields, "
        f"project rules, or hidden severity annotations."
    )
    response = chat_sync(prompt, system_prompt=BASELINE_SYSTEM_PROMPT, temperature=0.0)
    risk_level = parse_risk_level(response)
    return {
        "method": "pure_llm",
        "risk_level": risk_level,
        "risk_assessment_text": response,
        "evidence_used": [],
        "rules_matched": [],
    }


# ============================================================
# Method 2: naive_rag baseline
# ============================================================
def assess_naive_rag(
    entity_a: EntityA,
    entity_b: EntityB,
    patient_factors: list[str] | None = None,
    seed: int = 42,
    top_k: int = 8,
    evidence_path: str | Path = EVIDENCE_PATH,
) -> dict[str, Any]:
    """Baseline 2: BM25 keyword retrieval → LLM."""
    case = _format_case_minimal(entity_a, entity_b, patient_factors)
    retrieved = naive_rag_retrieve(entity_a, entity_b, patient_factors, top_k=top_k, evidence_path=evidence_path)
    evidence_text = _format_evidence([c for _, c in retrieved])
    prompt = (
        f"{case}\n\n"
        f"=== Retrieved Evidence (simple keyword search) ===\n{evidence_text}\n\n"
        f"Based only on this minimal case description + retrieved text, assess the sepsis × comorbidity "
        f"interaction risk. Do not assume curated registry flags or project rules."
    )
    response = chat_sync(prompt, system_prompt=BASELINE_SYSTEM_PROMPT, temperature=0.0)
    risk_level = parse_risk_level(response)
    return {
        "method": "naive_rag",
        "risk_level": risk_level,
        "risk_assessment_text": response,
        "evidence_used": [c.get("evidence_id", "") for _, c in retrieved],
        "rules_matched": [],
        "context_char_count": len(evidence_text),
        "evidence_chunks_retrieved": len(retrieved),
    }


# ============================================================
# Method 3: lightrag baseline (graph retrieval, no rules)
# ============================================================
async def assess_lightrag_async(
    entity_a: EntityA,
    entity_b: EntityB,
    patient_factors: list[str] | None = None,
    seed: int = 42,
    top_k: int = 8,
) -> dict[str, Any]:
    """Baseline 3: LightRAG graph retrieval → LLM (no rules)."""
    case = _format_case_minimal(entity_a, entity_b, patient_factors)
    # Ensure runtime then query on the shared loop via sync path is preferred;
    # this async entrypoint assumes it already runs ON the rag loop.
    synthesis = await _lightrag_query_async(entity_a, entity_b, patient_factors, top_k)
    prompt = (
        f"{case}\n\n"
        f"=== LightRAG graph synthesis ===\n{synthesis}\n\n"
        f"Using only the minimal case and graph synthesis above, classify the pair-specific "
        f"sepsis × comorbidity interaction risk."
    )
    response = chat_sync(prompt, system_prompt=LIGHTRAG_BASELINE_SYSTEM_PROMPT, temperature=0.0)
    risk_level = parse_risk_level(response)
    return {
        "method": "lightrag",
        "retrieval": "lightrag",
        "risk_level": risk_level,
        "risk_assessment_text": response,
        "lightrag_synthesis": synthesis,
        "rules_matched": [],
        "evidence_used": ["lightrag_synthesis"],
        "context_char_count": len(synthesis or ""),
        "evidence_chunks_retrieved": 1 if synthesis else 0,
    }


def assess_lightrag(*args, **kwargs) -> dict[str, Any]:
    """Sync wrapper: run assess_lightrag_async on the persistent LightRAG loop."""
    # Build a thin coroutine that uses shared runtime
    async def _go():
        # start/init if needed is handled by _rag_run path; ensure instance
        if _RAG_INSTANCE is None:
            # bootstrap via retrieve helper's start
            pass
        return await assess_lightrag_async(*args, **kwargs)

    # Ensure loop+instance exist first
    if _RAG_INSTANCE is None:
        _start_rag_loop_thread()
    return _rag_run(_go(), timeout=180.0)


# ============================================================
# Method 4: full_system (proposed)
# ============================================================
def assess_full_system(
    entity_a: EntityA,
    entity_b: EntityB,
    patient_factors: list[str] | None = None,
    seed: int = 42,
    top_k: int = 8,
    config: RuleEngineConfig | None = None,
    config_path: str | Path = RULES_PATH,
    use_lightrag: bool = False,  # set True to enable graph retrieval (slow)
) -> dict[str, Any]:
    """Proposed system: rules + (optional) LightRAG + LLM arbiter.

    By default, uses BM25 retrieval (faster) for evaluation; set use_lightrag=True
    to use the LightRAG index (more accurate but ~30s/case).

    LLM arbiter takes rule engine output + retrieved evidence and produces the final report.
    """
    # Step 1: rule engine
    rule_result = rule_assess(
        entity_a, entity_b, patient_factors,
        config=config, config_path=config_path,
    )

    # Step 2: retrieval — BM25 (default) or LightRAG (slow, graph)
    retrieval_backend = "lightrag" if use_lightrag else "bm25"
    if use_lightrag:
        retrieved = _lightrag_retrieve_for_case_sync(
            entity_a, entity_b, patient_factors, top_k
        )
        evidence_header = "=== Retrieved Evidence (LightRAG hybrid graph synthesis) ==="
    else:
        retrieved = [c for _, c in naive_rag_retrieve(
            entity_a, entity_b, patient_factors, top_k=top_k, evidence_path=EVIDENCE_PATH
        )]
        evidence_header = "=== Retrieved Evidence (BM25 keyword search) ==="
    evidence_text = _format_evidence(retrieved)

    # Step 3: LLM arbiter — combine rule output + evidence
    rule_signals_str = "\n".join(
        f"  - {s.rule_id} [{s.risk_level.value}] type={s.risk_type}: {s.rationale[:120]}"
        for s in rule_result.signals
    )
    case = _format_case(entity_a, entity_b, patient_factors)
    prompt = (
        f"{case}\n\n"
        f"=== Rule Engine Output ===\n"
        f"Risk level (proposed by rules): {rule_result.risk_level.value}\n"
        f"Risk types: {', '.join(rule_result.risk_types)}\n"
        f"Matched rules:\n{rule_signals_str or '  (no rules matched)'}\n\n"
        f"{evidence_header}\n{evidence_text}\n\n"
        f"As a clinical arbiter, integrate the rule engine output + evidence + your clinical judgment. "
        f"Prefer the rule engine when its mechanism clearly applies to THIS comorbidity phenotype; "
        f"DOWNGRADE false-broad matches (e.g. hypertension≠CHF fluid intolerance; "
        f"non-metastatic cancer≠metastatic poor prognosis; valvular disease≠arrhythmia QT rule). "
        f"Escalate above rules to HIGH only with pair-specific named evidence. "
        f"Output risk_level + risk_type + rationale + recommendation."
    )
    response = chat_sync(prompt, system_prompt=SYSTEM_PROMPT, temperature=0.0)
    final_risk = parse_risk_level(response)

    return {
        "method": "full_system",  # keep stable for evaluate.py; see retrieval field
        "retrieval": retrieval_backend,
        "risk_level": final_risk,
        "rule_engine_risk": rule_result.risk_level.value,
        "rule_engine_agrees": rule_result.risk_level.value == final_risk,
        "risk_assessment_text": response,
        "evidence_used": [c.get("evidence_id", "") for c in retrieved],
        "rules_matched": [s.rule_id for s in rule_result.signals],
        "n_rules_matched": len(rule_result.signals),
        "context_char_count": len(evidence_text),
        "evidence_chunks_retrieved": len(retrieved),
        "confidence": rule_result.confidence,
    }


# ============================================================
# Streamlit/system-demo wrapper
# ============================================================
@dataclass
class SafetyAgentConfig:
    """Runtime options for the interactive SAGE demo."""
    use_lightrag: bool = False
    use_llm_arbiter: bool = False
    tiered_arbiter: bool = True
    top_k_evidence: int = 5
    config_path: str | Path = RULES_PATH
    evidence_path: str | Path = EVIDENCE_PATH


class SafetyAgent:
    """Small class-based wrapper around SAGE rules + evidence + arbiter.

    The default path is fully offline and deterministic for demos. If
    ``use_llm_arbiter`` is enabled, the wrapper attempts the full-system LLM
    function and falls back to deterministic reporting on failure.
    """

    def __init__(
        self,
        evidence_store: EvidenceStore | None = None,
        lightrag: Any | None = None,
        llm_client: Any | None = None,
        config: SafetyAgentConfig | None = None,
    ) -> None:
        self.config = config or SafetyAgentConfig()
        self.evidence_store = evidence_store or EvidenceStore(self.config.evidence_path)
        self.lightrag = lightrag
        self.llm_client = llm_client

    def evaluate(
        self,
        entity_a: str | EntityA,
        entity_b: str | EntityB,
        patient_factors: list[str] | None = None,
        case_id: str = "sage_demo",
        top_k: int | None = None,
    ) -> SafetyReport:
        patient_factors = canonicalize_patient_factors(patient_factors)
        top_k = top_k or self.config.top_k_evidence
        ea = resolve_entity_a(entity_a) if not isinstance(entity_a, EntityA) else entity_a
        eb = resolve_entity_b(entity_b) if not isinstance(entity_b, EntityB) else entity_b

        rule_result = rule_assess(
            ea, eb, patient_factors,
            config_path=self.config.config_path,
        )
        # Offline scoring is rule-based. Displayed evidence must be the same
        # BM25 top-k set used by the optional LLM arbiter, not a second store.
        evidence = self._retrieve_bm25_evidence(ea, eb, patient_factors, top_k)
        retrieval_backend = "bm25"
        final_risk = rule_result.risk_level.value
        arbiter_text = (
            "Deterministic offline arbiter: final risk follows the rule engine. "
            "Displayed evidence is the BM25 top-k set retrieved for this case."
        )
        llm_label = "offline-demo"
        llm_role = "deterministic"
        live_fallback = False

        if self.config.use_llm_arbiter:
            try:
                result = assess_full_system(
                    ea, eb, patient_factors, top_k=top_k,
                    config_path=self.config.config_path,
                    use_lightrag=False,  # public demo never enables LightRAG
                )
                evidence_ids = [eid for eid in result.get("evidence_used", []) if eid]
                aligned = self.evidence_store.get_many(evidence_ids)
                if evidence_ids and [item.evidence_id for item in aligned] != evidence_ids:
                    raise RuntimeError("LLM evidence trace could not be aligned with the local library.")
                evidence = aligned or evidence
                final_risk = result.get("risk_level", final_risk)
                arbiter_text = result.get("risk_assessment_text", arbiter_text)
                retrieval_backend = result.get("retrieval", retrieval_backend)
                llm_label = "LLM arbiter"
                llm_role = "clinical arbiter"
            except Exception:
                live_fallback = True
                llm_label = "offline-fallback"
                llm_role = "deterministic"
                arbiter_text = (
                    "Live LLM arbitration was unavailable. The displayed decision "
                    "fell back to the deterministic offline rule engine."
                )

        try:
            risk_level = RiskLevel(final_risk)
        except ValueError:
            risk_level = rule_result.risk_level
        risk_assessment = RiskAssessment(
            risk_level=risk_level,
            risk_types=rule_result.risk_types,
            signals=rule_result.signals,
            confidence=rule_result.confidence,
            confidence_score=rule_result.confidence_score,
        )
        report_text = build_report_text(ea, eb, patient_factors, risk_assessment, evidence, arbiter_text)
        context_chars = sum(len(ev.text) for ev in evidence)
        return SafetyReport(
            case_id=case_id,
            entity_a=ea.primary_name,
            entity_b=eb.primary_name,
            patient_factors=patient_factors,
            risk_assessment=risk_assessment,
            evidence=evidence,
            report_text=report_text,
            context_char_count=context_chars,
            metadata={
                "entity_a_id": ea.entity_a_id or ea.sepsis_focus_id,
                "entity_b_id": eb.entity_b_id,
                "entity_a_flags": ea.flags,
                "entity_b_flags": eb.flags,
                "entity_a_category": ea.category,
                "entity_b_category": eb.comorbidity_category,
                "retrieval_backend": retrieval_backend,
                "llm_label": llm_label,
                "llm_role": llm_role,
                "arbiter_text": arbiter_text,
                "rule_engine_risk": rule_result.risk_level.value,
                "n_signals": len(rule_result.signals),
                "n_evidence": len(evidence),
                "evidence_ids": [item.evidence_id for item in evidence],
                "live_fallback": live_fallback,
                "patient_factors_canonical": patient_factors,
            },
        )

    def _retrieve_bm25_evidence(
        self,
        entity_a: EntityA,
        entity_b: EntityB,
        patient_factors: list[str],
        top_k: int,
    ) -> list[EvidenceChunk]:
        retrieved = naive_rag_retrieve(
            entity_a,
            entity_b,
            patient_factors,
            top_k=top_k,
            evidence_path=self.config.evidence_path,
        )
        chunks: list[EvidenceChunk] = []
        for _score, raw in retrieved:
            evidence_id = str(raw.get("evidence_id", ""))
            stored = self.evidence_store.get(evidence_id) if evidence_id else None
            if stored is not None:
                chunks.append(stored)
                continue
            try:
                chunks.append(EvidenceChunk(**raw))
            except Exception:
                continue
        return chunks


# Process-level LightRAG runtime: ONE persistent event loop in a background thread.
# LightRAG / nano-vectordb bind locks & queues to the loop that initialized them;
# calling asyncio.run() per case creates a new loop and breaks subsequent queries.
_RAG_INSTANCE = None
_RAG_LOOP = None
_RAG_THREAD = None
_RAG_READY = None  # threading.Event
_RAG_INIT_ERROR = None
_RAG_LOCK = None  # threading.Lock for init + exclusive query


def _get_rag_lock():
    import threading
    global _RAG_LOCK
    if _RAG_LOCK is None:
        _RAG_LOCK = threading.Lock()
    return _RAG_LOCK


def _start_rag_loop_thread():
    """Start a daemon thread that owns the LightRAG asyncio loop forever."""
    import threading
    import asyncio as _aio
    global _RAG_LOOP, _RAG_THREAD, _RAG_READY, _RAG_INIT_ERROR, _RAG_INSTANCE

    if _RAG_THREAD is not None and _RAG_THREAD.is_alive():
        return

    _RAG_READY = threading.Event()

    def _runner():
        global _RAG_LOOP, _RAG_INSTANCE, _RAG_INIT_ERROR
        loop = _aio.new_event_loop()
        _aio.set_event_loop(loop)
        _RAG_LOOP = loop
        try:
            from .lightrag_adapter import build_lightrag, init_storages
            rag = build_lightrag(workspace_dir="data/processed/lightrag_index")
            loop.run_until_complete(init_storages(rag))
            _RAG_INSTANCE = rag
        except Exception as e:
            _RAG_INIT_ERROR = e
        finally:
            _RAG_READY.set()
        # Keep loop alive for run_coroutine_threadsafe
        loop.run_forever()

    t = threading.Thread(target=_runner, name="lightrag-loop", daemon=True)
    _RAG_THREAD = t
    t.start()
    # Wait until init finishes (success or fail)
    _RAG_READY.wait(timeout=180)
    if _RAG_INIT_ERROR is not None:
        raise RuntimeError(f"LightRAG init failed: {_RAG_INIT_ERROR}") from _RAG_INIT_ERROR
    if _RAG_INSTANCE is None:
        raise RuntimeError("LightRAG init timed out or returned no instance")


def _rag_run(coro, timeout: float = 180.0):
    """Run a coroutine on the persistent LightRAG loop and return its result."""
    import asyncio as _aio
    lock = _get_rag_lock()
    with lock:
        if _RAG_INSTANCE is None or _RAG_LOOP is None or not _RAG_LOOP.is_running():
            _start_rag_loop_thread()
        fut = _aio.run_coroutine_threadsafe(coro, _RAG_LOOP)
        return fut.result(timeout=timeout)


async def _lightrag_query_async(
    entity_a: EntityA,
    entity_b: EntityB,
    patient_factors: list[str] | None,
    top_k: int,
) -> str:
    from .lightrag_adapter import query_evidence
    query = (
        f"sepsis focus '{entity_a.primary_name}' with comorbidity '{entity_b.primary_name}'; "
        f"risks, contraindications, treatment adjustments. "
        f"Patient factors: {', '.join(patient_factors) if patient_factors else 'none'}."
    )
    return await query_evidence(_RAG_INSTANCE, query, mode="hybrid", top_k=top_k)


def _lightrag_retrieve_for_case_sync(
    entity_a: EntityA,
    entity_b: EntityB,
    patient_factors: list[str] | None,
    top_k: int,
) -> list[dict]:
    """Thread-safe LightRAG retrieve via persistent event loop."""
    synthesis = _rag_run(
        _lightrag_query_async(entity_a, entity_b, patient_factors, top_k),
        timeout=180.0,
    )
    return [{
        "evidence_id": "lightrag_synthesis",
        "title": "LightRAG Synthesis",
        "text": synthesis or "(empty LightRAG synthesis)",
        "evidence_level": "synthesis",
        "doi": "",
        "pmid": "",
    }]


# Keep async helper name for any external callers
async def _lightrag_retrieve_for_case(
    entity_a: EntityA,
    entity_b: EntityB,
    patient_factors: list[str] | None,
    top_k: int,
) -> list[dict]:
    synthesis = await _lightrag_query_async(entity_a, entity_b, patient_factors, top_k)
    return [{
        "evidence_id": "lightrag_synthesis",
        "title": "LightRAG Synthesis",
        "text": synthesis or "(empty LightRAG synthesis)",
        "evidence_level": "synthesis",
        "doi": "",
        "pmid": "",
    }]


async def _ensure_shared_rag(workspace_dir: str | Path = "data/processed/lightrag_index"):
    """Compatibility shim: ensure RAG is up (starts thread if needed)."""
    if _RAG_INSTANCE is None:
        # Must start from sync context ideally; if already in loop thread this is fine only once
        _start_rag_loop_thread()
    return _RAG_INSTANCE


# ============================================================
# Convenience: run all 4 methods on one case
# ============================================================
def assess_all_methods(
    entity_a: EntityA,
    entity_b: EntityB,
    patient_factors: list[str] | None = None,
    seed: int = 42,
    include_lightrag: bool = False,  # slow; skip by default for batch runs
    config_path: str | Path = RULES_PATH,
) -> dict[str, dict[str, Any]]:
    """Run all 4 methods on the same case. Returns {method_name: result}."""
    results: dict[str, dict[str, Any]] = {}
    results["pure_llm"] = assess_pure_llm(entity_a, entity_b, patient_factors, seed=seed)
    results["naive_rag"] = assess_naive_rag(entity_a, entity_b, patient_factors, seed=seed)
    if include_lightrag:
        results["lightrag"] = assess_lightrag(entity_a, entity_b, patient_factors, seed=seed)
    results["full_system"] = assess_full_system(
        entity_a, entity_b, patient_factors, seed=seed, config_path=config_path,
    )
    return results
