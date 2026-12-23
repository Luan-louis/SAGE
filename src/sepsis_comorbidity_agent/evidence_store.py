"""Local evidence store for the SAGE system demo."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Iterable

from .paths import EVIDENCE_PATH, resolve_path
from .schemas import EntityA, EntityB, EvidenceChunk

DEFAULT_EVIDENCE_PATH = EVIDENCE_PATH


class EvidenceStore:
    """Load and search local evidence chunks.

    The search method is deliberately simple and deterministic for demos. It
    scores evidence chunks by overlap with entity names, flags, patient factors,
    and general sepsis terms, then returns valid ``EvidenceChunk`` objects.
    """

    def __init__(self, path: str | Path = DEFAULT_EVIDENCE_PATH) -> None:
        self.path = resolve_path(path, DEFAULT_EVIDENCE_PATH)
        self._chunks: list[EvidenceChunk] | None = None
        self._by_id: dict[str, EvidenceChunk] | None = None

    @property
    def chunks(self) -> list[EvidenceChunk]:
        if self._chunks is None:
            self._chunks = []
            if not self.path.exists():
                raise FileNotFoundError("Evidence library is not available.")
            with self.path.open("r", encoding="utf-8") as fh:
                for line in fh:
                    if not line.strip():
                        continue
                    data = json.loads(line)
                    try:
                        self._chunks.append(EvidenceChunk(**data))
                    except Exception:
                        # Keep demo robust to partially populated legacy rows.
                        data.setdefault("source", data.get("source_type", "unknown"))
                        data.setdefault("source_type", "unknown")
                        data.setdefault("title", data.get("evidence_id", "Untitled evidence"))
                        data.setdefault("text", "")
                        self._chunks.append(EvidenceChunk(**data))
        return self._chunks

    @property
    def by_id(self) -> dict[str, EvidenceChunk]:
        if self._by_id is None:
            self._by_id = {c.evidence_id: c for c in self.chunks}
        return self._by_id

    def get(self, evidence_id: str) -> EvidenceChunk | None:
        return self.by_id.get(evidence_id)

    def get_many(self, evidence_ids: Iterable[str]) -> list[EvidenceChunk]:
        return [c for eid in evidence_ids if (c := self.get(eid)) is not None]

    def search(
        self,
        entity_a: EntityA,
        entity_b: EntityB,
        patient_factors: list[str] | None = None,
        top_k: int = 5,
    ) -> list[EvidenceChunk]:
        terms = {
            "sepsis", "septic", "infection", "comorbidity",
            entity_a.primary_name.lower(), entity_b.primary_name.lower(),
            entity_a.category.lower(), entity_b.comorbidity_category.lower(),
            *(f.lower() for f in entity_a.flags),
            *(f.lower() for f in entity_b.flags),
            *(f.lower() for f in (patient_factors or [])),
        }
        terms = {t for t in terms if t}
        scored: list[tuple[float, EvidenceChunk]] = []
        for chunk in self.chunks:
            hay = " ".join([
                chunk.evidence_id, chunk.title, chunk.source, chunk.source_type,
                chunk.evidence_relation, chunk.text, " ".join(chunk.risk_types),
                " ".join(chunk.entities_a), " ".join(chunk.entities_b),
            ]).lower()
            score = sum(1.0 for t in terms if t and t in hay)
            if entity_a.entity_a_id and entity_a.entity_a_id in chunk.entities_a:
                score += 4
            if entity_b.entity_b_id and entity_b.entity_b_id in chunk.entities_b:
                score += 4
            score += float(chunk.weight or 0) * 0.05
            if score > 0:
                scored.append((score, chunk))
        scored.sort(key=lambda x: x[0], reverse=True)
        return [chunk for _, chunk in scored[:top_k]]
