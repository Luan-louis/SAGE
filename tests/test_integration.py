"""Offline SafetyAgent integration checks."""
from __future__ import annotations

from sepsis_comorbidity_agent.safety_agent import SafetyAgent, SafetyAgentConfig
from sepsis_comorbidity_agent.schemas import RiskLevel


def test_offline_agent_returns_report() -> None:
    agent = SafetyAgent(config=SafetyAgentConfig(use_llm_arbiter=False, use_lightrag=False))
    report = agent.evaluate("sf001", "cm002", ["severe_renal_impairment"])
    assert report.risk_assessment.risk_level in {RiskLevel.HIGH, RiskLevel.MEDIUM, RiskLevel.LOW, RiskLevel.UNKNOWN}
    assert report.report_text.startswith("# SAGE")
    assert report.metadata["llm_label"] == "offline-demo"
    assert "research demonstration only" in report.report_text.lower()
