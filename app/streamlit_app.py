"""SAGE public research demo.

Default pathway: offline deterministic rules + local BM25 evidence retrieval.
Live LLM arbitration is disabled unless ENABLE_LIVE_LLM is set on the server.
Visitors cannot supply API keys. LightRAG is not used.
"""
from __future__ import annotations

import html
import json
import os
import re
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

import streamlit as st
import yaml

from sepsis_comorbidity_agent.evidence_store import EvidenceStore
from sepsis_comorbidity_agent.normalize import (
    display_name,
    load_entity_a_registry,
    load_entity_b_registry,
    load_zh_names,
    search_entities_a,
    search_entities_b,
)
from sepsis_comorbidity_agent.patient_factors import (
    DEMO_UI_FACTORS,
    FACTOR_LABELS_EN,
    FACTOR_LABELS_ZH,
    canonicalize_patient_factors,
)
from sepsis_comorbidity_agent.paths import EVIDENCE_PATH, RULES_PATH
from sepsis_comorbidity_agent.safety_agent import SafetyAgent, SafetyAgentConfig

RISK_META = {
    "high": {"color": "#C2413A", "bg": "#FDECEC", "icon": "▲", "en": "HIGH", "zh": "高风险"},
    "medium": {"color": "#B86E00", "bg": "#FFF4E5", "icon": "◆", "en": "MEDIUM", "zh": "中风险"},
    "low": {"color": "#2F7D4A", "bg": "#E8F6EE", "icon": "●", "en": "LOW", "zh": "低风险"},
    "unknown": {"color": "#4F6D7A", "bg": "#EEF3F6", "icon": "■", "en": "UNKNOWN", "zh": "未知 / 未匹配"},
}

DEMO_CASES = [
    {
        "id": "high_uti_cirrhosis",
        "en": "HIGH: UTI × cirrhosis",
        "zh": "高风险：尿感 × 肝硬化",
        "a": "sf017",
        "b": "cm006",
        "factors": ["severe_liver_impairment"],
    },
    {
        "id": "high_pna_ckd",
        "en": "HIGH: pneumonia × CKD",
        "zh": "高风险：肺炎 × 肾病",
        "a": "sf001",
        "b": "cm002",
        "factors": ["elderly", "severe_renal_impairment"],
    },
    {
        "id": "medium_pna_copd",
        "en": "MEDIUM: pneumonia × COPD",
        "zh": "中风险：肺炎 × COPD",
        "a": "sf001",
        "b": "cm003",
        "factors": [],
    },
    {
        "id": "unknown_cellulitis_htn",
        "en": "UNKNOWN: cellulitis × HTN",
        "zh": "未知：蜂窝织炎 × 高血压",
        "a": "sf023",
        "b": "cm022",
        "factors": [],
    },
]

TEXT = {
    "en": {
        "title": "SAGE",
        "subtitle": "Sepsis focus × comorbidity research risk screening",
        "badge": "Research Demo · Offline",
        "lang": "Language",
        "privacy": "Do not enter patient names, national IDs, medical record numbers, or other identifiable information. Select standardized entities only.",
        "no_freetext": "This demo does not extract diagnoses from free-text notes. Choose a standard infection focus and comorbidity.",
        "disclaimer": "Research demonstration only. Not for real-patient diagnosis or treatment. SAGE is not a clinically validated system.",
        "steps": "Three steps",
        "step1": "1. Choose a sepsis focus (30)",
        "step2": "2. Choose a comorbidity (40)",
        "step3": "3. Select patient factors and run",
        "demos": "Load a demonstration case",
        "search_a": "Search infection focus (English, Chinese, alias, or ID)",
        "search_b": "Search comorbidity (English, Chinese, alias, or ID)",
        "focus": "Sepsis focus",
        "comorbidity": "Comorbidity",
        "factors": "Patient modifiers that enter the rule engine",
        "factor_note": "Only these modifiers can change the rule-engine score. Pregnancy and pediatric rules apply only to limited flag combinations in the library.",
        "snapshot": "Clinical snapshot (display only)",
        "snapshot_note": "Blood pressure, vasopressors, microbiology, and source-control fields are for review context. Changing them does not change the model score.",
        "run": "Run assessment",
        "running": "Running offline rules and BM25 evidence retrieval…",
        "done": "Assessment complete. Results are shown below.",
        "hero": "Final risk assessment",
        "rule_risk": "Rule-engine risk",
        "matched": "Matched rules",
        "confidence": "Confidence index",
        "confidence_note": "Rule confidence index (not a clinical probability)",
        "summary": "Recommendation summary",
        "no_signal": "No deterministic rule matched. UNKNOWN is not low risk and is not a reason to defer review.",
        "tab_mech": "Mechanisms & advice",
        "tab_rules": "Matched rules",
        "tab_ev": "Literature evidence",
        "tab_report": "Report export",
        "tab_lib": "Rule library",
        "tab_method": "Methods & limitations",
        "download_md": "Download Markdown report",
        "download_json": "Download JSON report",
        "pmid": "PMID",
        "doi": "DOI",
        "retrieval": "Retrieval method",
        "offline_mode": "OFFLINE",
        "live_mode": "LIVE LLM",
        "fallback": "Live LLM failed. This result used the offline rule engine.",
        "need_selection": "Select both a sepsis focus and a comorbidity before running.",
        "error": "The assessment could not be completed. Check the selected entities and try again.",
        "missing": "A required knowledge file is unavailable. Please contact the site maintainer.",
        "password": "Access password",
        "password_go": "Enter",
        "password_bad": "Incorrect password.",
        "age": "Age group (display only)",
        "organ": "Organ function (display only)",
        "hemo": "Hemodynamics (display only)",
        "micro": "Microbiology (display only)",
        "source": "Source control (display only)",
        "kb": "Knowledge base",
        "limits": "Limitations",
        "limits_body": "Risk is produced by a deterministic rule library plus local literature chunks. The confidence index is a heuristic based on the number and severity of matched rules, not a calibrated clinical probability. LightRAG graph retrieval is disabled because no index is shipped with this demo. Live LLM arbitration is disabled by default on the public site.",
        "arch": "How this demo works",
        "arch_body": "1) Normalize the selected focus and comorbidity to canonical IDs. 2) Match 16 interaction rules and 6 patient-factor escalation rules. 3) Retrieve local BM25 evidence. 4) Export an auditable Markdown/JSON report. Internal computation always uses canonical IDs; Chinese names are display/search only.",
        "rule_lib": "Deterministic interaction rules",
        "pf_lib": "Patient-factor escalation rules",
        "footer": "SAGE · Apache-2.0 · Research demo only · Not for clinical care",
        "citation": "If you use SAGE, cite the manuscript (preprint in preparation) and LightRAG (Guo et al., Findings of EMNLP 2025).",
        "empty_search": "No matching entities. Try another English name, Chinese name, alias, or ID.",
        "choose_factor": "Choose modifiers",
        "yes": "Yes",
        "no": "No",
        "evidence_used": "Evidence shown below is the same BM25 set used for this assessment.",
    },
    "zh": {
        "title": "SAGE",
        "subtitle": "脓毒症感染灶 × 合并症科研风险筛查",
        "badge": "科研演示 · 离线",
        "lang": "语言",
        "privacy": "请勿输入患者姓名、身份证号、住院号或其他可识别信息。本站只接受标准化实体选择。",
        "no_freetext": "本演示不支持直接输入完整病历并自动诊断。请选择标准感染灶与合并症。",
        "disclaimer": "仅供科研演示，不构成医疗建议，不用于真实患者诊疗。SAGE 不是经过临床验证的系统。",
        "steps": "三步完成评估",
        "step1": "1. 选择感染灶（30 类）",
        "step2": "2. 选择合并症（40 类）",
        "step3": "3. 选择患者因素并运行",
        "demos": "一键载入演示病例",
        "search_a": "搜索感染灶（中文名、英文名、别名或 ID）",
        "search_b": "搜索合并症（中文名、英文名、别名或 ID）",
        "focus": "脓毒症感染灶",
        "comorbidity": "合并症",
        "factors": "进入规则引擎的患者修饰因素",
        "factor_note": "只有这些修饰因素可能改变规则评分。妊娠与儿童规则仅在规则库规定的有限标志组合下触发。",
        "snapshot": "临床快照（仅展示）",
        "snapshot_note": "血压、升压药、微生物学、源控制等字段只用于审阅展示，修改这些数值不会改变模型评分。",
        "run": "运行评估",
        "running": "正在运行离线规则与 BM25 证据检索…",
        "done": "评估完成，结果见下方。",
        "hero": "最终风险评估",
        "rule_risk": "规则初判",
        "matched": "是否命中规则",
        "confidence": "置信指标",
        "confidence_note": "规则置信指标（非临床概率）",
        "summary": "建议摘要",
        "no_signal": "当前未命中确定性规则。UNKNOWN 不是低风险，也不能作为推迟审阅的理由。",
        "tab_mech": "机制与建议",
        "tab_rules": "命中规则",
        "tab_ev": "文献证据",
        "tab_report": "报告导出",
        "tab_lib": "规则库",
        "tab_method": "方法与局限性",
        "download_md": "下载 Markdown 报告",
        "download_json": "下载 JSON 报告",
        "pmid": "PMID",
        "doi": "DOI",
        "retrieval": "检索方式",
        "offline_mode": "离线",
        "live_mode": "LIVE 大模型",
        "fallback": "Live LLM 调用失败。本次结果已回退到离线规则引擎。",
        "need_selection": "请先选择感染灶和合并症，再运行评估。",
        "error": "评估未能完成。请检查所选实体后重试。",
        "missing": "必要的知识库文件不可用，请联系站点维护者。",
        "password": "访问密码",
        "password_go": "进入",
        "password_bad": "密码不正确。",
        "age": "年龄分层（仅展示）",
        "organ": "脏器功能（仅展示）",
        "hemo": "血流动力学（仅展示）",
        "micro": "微生物学（仅展示）",
        "source": "源控制（仅展示）",
        "kb": "知识库",
        "limits": "局限性",
        "limits_body": "风险由确定性规则库与本地文献证据块产生。置信指标是根据命中规则数量与严重度得到的启发式分数，不是经过校准的临床概率。本演示未附带 LightRAG 索引，因此图检索默认关闭。公网站点默认关闭 Live LLM。",
        "arch": "本演示如何工作",
        "arch_body": "1）将所选感染灶与合并症规范到标准 ID。2）匹配 16 条交互规则与 6 条患者因素升级规则。3）检索本地 BM25 证据。4）导出可审计的 Markdown/JSON 报告。内部计算始终使用标准 ID；中文名称仅用于展示与搜索。",
        "rule_lib": "确定性交互规则",
        "pf_lib": "患者因素升级规则",
        "footer": "SAGE · Apache-2.0 · 仅供科研演示 · 不用于临床诊疗",
        "citation": "如使用 SAGE，请引用论文稿（预印本准备中）以及 LightRAG（Guo et al., Findings of EMNLP 2025）。",
        "empty_search": "没有匹配实体。请尝试其他中文名、英文名、别名或 ID。",
        "choose_factor": "选择修饰因素",
        "yes": "是",
        "no": "否",
        "evidence_used": "下方展示的证据就是本次评估所依据的同一组 BM25 检索结果。",
    },
}

CSS = """
<style>
html, body, [class*="css"] { font-family: "Segoe UI", "Noto Sans SC", "Microsoft YaHei", "PingFang SC", sans-serif; }
.block-container { max-width: 1180px; padding-top: 1.1rem; padding-bottom: 3.2rem; }
.sage-top { background: linear-gradient(120deg, #0B1F33 0%, #12344d 55%, #0F6E6B 100%); color: #fff; border-radius: 16px; padding: 1.15rem 1.3rem 1.05rem; margin-bottom: 0.9rem; }
.sage-top h1 { margin: 0; font-size: 1.85rem; letter-spacing: -0.03em; color: #fff; }
.sage-top p { margin: 0.25rem 0 0.55rem; color: #d7e6ee; }
.sage-badge { display: inline-block; background: #e8f6f5; color: #0F6E6B; border-radius: 999px; padding: 0.18rem 0.7rem; font-size: 0.78rem; font-weight: 700; }
.sage-card { background: #fff; border: 1px solid #d9e3ea; border-radius: 14px; padding: 0.95rem 1.05rem; margin: 0.45rem 0 0.8rem; overflow-wrap: anywhere; word-break: break-word; }
.sage-hero { border-radius: 16px; padding: 1.1rem 1.2rem; margin: 0.6rem 0 0.9rem; border: 1px solid #d9e3ea; }
.sage-hero .lvl { font-size: 2rem; font-weight: 800; line-height: 1.15; margin: 0.2rem 0; }
.sage-muted { color: #52606d; }
.sage-footer { position: sticky; bottom: 0; background: #0B1F33; color: #e8eef2; padding: 0.65rem 0.9rem; border-radius: 10px; margin-top: 1.4rem; font-size: 0.86rem; }
.stButton button { white-space: normal; height: auto; min-height: 2.8rem; line-height: 1.25; }
pre, code, .stMarkdown { overflow-wrap: anywhere; word-break: break-word; }
div[data-testid="stMetricValue"] { overflow-wrap: anywhere; }
@media (max-width: 768px) {
  .sage-top h1 { font-size: 1.45rem; }
  .sage-hero .lvl { font-size: 1.55rem; }
  .block-container { padding-left: 0.8rem; padding-right: 0.8rem; }
}
</style>
"""


def _secrets_file_present() -> bool:
    candidates = [
        ROOT / ".streamlit" / "secrets.toml",
        Path.home() / ".streamlit" / "secrets.toml",
    ]
    return any(path.exists() for path in candidates)


def _secret(name: str, default: str = "") -> str:
    # Accessing st.secrets when no secrets.toml exists makes Streamlit render a
    # public warning banner. Fall back to environment variables in that case.
    if _secrets_file_present():
        try:
            if name in st.secrets:
                return str(st.secrets[name]).strip()
        except Exception:
            pass
    return os.getenv(name, default).strip()


def live_llm_enabled() -> bool:
    return _secret("ENABLE_LIVE_LLM", "false").lower() in {"1", "true", "yes", "on"}


def _safe_filename(text: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", text).strip("._")
    return cleaned[:80] or "sage_report"


@st.cache_resource(show_spinner=False)
def get_offline_agent() -> SafetyAgent:
    return SafetyAgent(
        EvidenceStore(EVIDENCE_PATH),
        config=SafetyAgentConfig(
            use_llm_arbiter=False,
            use_lightrag=False,
            top_k_evidence=8,
            config_path=RULES_PATH,
            evidence_path=EVIDENCE_PATH,
        ),
    )


@st.cache_resource(show_spinner=False)
def get_live_agent() -> SafetyAgent:
    return SafetyAgent(
        EvidenceStore(EVIDENCE_PATH),
        config=SafetyAgentConfig(
            use_llm_arbiter=True,
            use_lightrag=False,
            top_k_evidence=8,
            config_path=RULES_PATH,
            evidence_path=EVIDENCE_PATH,
        ),
    )


@st.cache_data(show_spinner=False)
def load_rule_library() -> tuple[list[dict], dict[str, dict]]:
    with open(RULES_PATH, encoding="utf-8") as fh:
        raw = yaml.safe_load(fh)
    return raw.get("rules", []), raw.get("patient_factor_rules", {})


@st.cache_data(show_spinner=False)
def kb_counts() -> dict[str, int]:
    n_chunks = 0
    with open(EVIDENCE_PATH, encoding="utf-8") as fh:
        for line in fh:
            if line.strip():
                n_chunks += 1
    return {
        "a": len(load_entity_a_registry()),
        "b": len(load_entity_b_registry()),
        "chunks": n_chunks,
    }


def init_state() -> None:
    defaults = {
        "lang": "zh",
        "a_id": "sf017",
        "b_id": "cm006",
        "factors": ["severe_liver_impairment"],
        "last_report": None,
        "last_sig": None,
        "just_ran": False,
        "auth_ok": False,
        "eval_error": "",
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


def require_password(t: dict[str, str]) -> bool:
    expected = _secret("SAGE_ACCESS_PASSWORD", "")
    if not expected:
        return True
    if st.session_state.get("auth_ok"):
        return True
    st.markdown(CSS, unsafe_allow_html=True)
    st.markdown(f"<div class='sage-top'><h1>SAGE</h1><p>{html.escape(t['disclaimer'])}</p></div>", unsafe_allow_html=True)
    typed = st.text_input(t["password"], type="password")
    if st.button(t["password_go"], type="primary"):
        if typed == expected:
            st.session_state.auth_ok = True
            st.rerun()
        st.error(t["password_bad"])
    return False


def factor_label(key: str, lang: str) -> str:
    table = FACTOR_LABELS_ZH if lang == "zh" else FACTOR_LABELS_EN
    return table.get(key, key)


def entity_options(kind: str, query: str, lang: str) -> list[str]:
    if kind == "a":
        hits = search_entities_a(query, lang=lang)
        return [key for key, _rec in hits]
    hits = search_entities_b(query, lang=lang)
    return [key for key, _rec in hits]


def label_for(kind: str, entity_id: str, lang: str) -> str:
    if kind == "a":
        rec = load_entity_a_registry()[entity_id]
    else:
        rec = load_entity_b_registry()[entity_id]
    return display_name(entity_id, rec.primary_name, lang=lang)


def apply_demo(case: dict[str, Any]) -> None:
    st.session_state.a_id = case["a"]
    st.session_state.b_id = case["b"]
    st.session_state.factors = canonicalize_patient_factors(case["factors"])
    st.session_state.last_report = None
    st.session_state.last_sig = None


def render_header(t: dict[str, str], lang: str, live_used: bool, fallback: bool) -> None:
    mode = t["live_mode"] if live_used and not fallback else t["offline_mode"]
    badge = t["badge"] if not live_llm_enabled() else f"{t['badge']} · {mode}"
    st.markdown(
        f"<div class='sage-top'><h1>{html.escape(t['title'])}</h1>"
        f"<p>{html.escape(t['subtitle'])}</p>"
        f"<span class='sage-badge'>{html.escape(badge)}</span></div>",
        unsafe_allow_html=True,
    )
    st.info(t["privacy"])
    st.caption(t["no_freetext"])


def render_hero(report: Any, t: dict[str, str], lang: str) -> None:
    risk = report.risk_assessment.risk_level.value
    meta = RISK_META[risk]
    label = meta["zh"] if lang == "zh" else meta["en"]
    matched = t["yes"] if report.risk_assessment.signals else t["no"]
    a_id = report.metadata.get("entity_a_id", "")
    b_id = report.metadata.get("entity_b_id", "")
    pair = f"{label_for('a', a_id, lang)} × {label_for('b', b_id, lang)}"
    st.markdown(
        f"<div class='sage-hero' style='background:{meta['bg']};border-left:8px solid {meta['color']}'>"
        f"<div class='sage-muted'>{html.escape(t['hero'])}</div>"
        f"<div class='lvl' style='color:{meta['color']}'>{meta['icon']} {html.escape(label)}</div>"
        f"<div>{html.escape(pair)}</div></div>",
        unsafe_allow_html=True,
    )
    c1, c2, c3 = st.columns(3)
    c1.metric(t["rule_risk"], str(report.metadata.get("rule_engine_risk", "unknown")).upper())
    c2.metric(t["matched"], matched)
    c3.metric(t["confidence"], f"{report.risk_assessment.confidence_score:.0%}")
    st.caption(t["confidence_note"])


def pmid_link(pmid: str) -> str:
    pmid = (pmid or "").strip()
    if pmid.isdigit():
        return f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/"
    return ""


def doi_link(doi: str) -> str:
    doi = (doi or "").strip()
    if doi:
        return f"https://doi.org/{doi}"
    return ""


def main() -> None:
    st.set_page_config(page_title="SAGE Research Demo", page_icon="S", layout="wide")
    init_state()
    lang = st.session_state.lang
    t = TEXT[lang]
    if not require_password(t):
        return

    st.markdown(CSS, unsafe_allow_html=True)
    top_l, top_r = st.columns([4, 1])
    with top_r:
        choice = st.radio(t["lang"], ["中文", "English"], index=0 if lang == "zh" else 1, horizontal=True)
        st.session_state.lang = "zh" if choice == "中文" else "en"
        lang = st.session_state.lang
        t = TEXT[lang]

    report = st.session_state.last_report
    live_used = bool(report and report.metadata.get("llm_label") == "LLM arbiter")
    fallback = bool(report and report.metadata.get("live_fallback"))
    with top_l:
        render_header(t, lang, live_used, fallback)

    if fallback:
        st.warning(t["fallback"])

    report = st.session_state.last_report
    if report is not None:
        if st.session_state.just_ran:
            st.success(t["done"])
            st.session_state.just_ran = False
        render_hero(report, t, lang)
        if report.risk_assessment.signals:
            st.markdown(f"**{t['summary']}**")
            st.write(report.risk_assessment.signals[0].recommendation)
        else:
            st.warning(t["no_signal"])

    st.markdown(f"### {t['demos']}")
    demo_cols = st.columns(4)
    for col, case in zip(demo_cols, DEMO_CASES):
        with col:
            if st.button(case[lang], use_container_width=True, key=f"demo_{case['id']}"):
                apply_demo(case)
                st.rerun()

    st.markdown(f"### {t['steps']}")
    st.caption(f"{t['step1']}  →  {t['step2']}  →  {t['step3']}")

    left, right = st.columns(2)
    with left:
        q_a = st.text_input(t["search_a"], key="search_a")
        options_a = entity_options("a", q_a, lang)
        if not options_a:
            st.warning(t["empty_search"])
            options_a = list(load_entity_a_registry())
        if st.session_state.a_id not in options_a:
            options_a = [st.session_state.a_id] + options_a
        st.session_state.a_id = st.selectbox(
            t["focus"],
            options_a,
            index=options_a.index(st.session_state.a_id),
            format_func=lambda key: label_for("a", key, lang),
        )
    with right:
        q_b = st.text_input(t["search_b"], key="search_b")
        options_b = entity_options("b", q_b, lang)
        if not options_b:
            st.warning(t["empty_search"])
            options_b = list(load_entity_b_registry())
        if st.session_state.b_id not in options_b:
            options_b = [st.session_state.b_id] + options_b
        st.session_state.b_id = st.selectbox(
            t["comorbidity"],
            options_b,
            index=options_b.index(st.session_state.b_id),
            format_func=lambda key: label_for("b", key, lang),
        )

    selected_factors = st.multiselect(
        t["factors"],
        options=list(DEMO_UI_FACTORS),
        default=[f for f in canonicalize_patient_factors(st.session_state.factors) if f in DEMO_UI_FACTORS],
        format_func=lambda key: factor_label(key, lang),
        placeholder=t["choose_factor"],
    )
    st.session_state.factors = selected_factors
    st.caption(t["factor_note"])

    with st.expander(t["snapshot"], expanded=False):
        st.caption(t["snapshot_note"])
        s1, s2, s3 = st.columns(3)
        if lang == "zh":
            s1.selectbox(t["age"], ["<65 岁", "65–74 岁", "≥75 岁"], index=1)
            s2.selectbox(t["organ"], ["未记录脏器支持约束", "严重肝功能不全", "严重肾功能不全"], index=0)
            s3.selectbox(t["hemo"], ["未记录升压药", "需要升压药"], index=0)
            s4, s5 = st.columns(2)
            s4.selectbox(t["micro"], ["培养未回报", "已鉴定目标病原"], index=0)
            s5.selectbox(t["source"], ["评估中", "已完成"], index=0)
        else:
            s1.selectbox(t["age"], ["<65 years", "65–74 years", "≥75 years"], index=1)
            s2.selectbox(t["organ"], ["No recorded organ-support constraint", "Severe hepatic impairment", "Severe renal impairment"], index=0)
            s3.selectbox(t["hemo"], ["No vasopressor recorded", "Vasopressor requirement"], index=0)
            s4, s5 = st.columns(2)
            s4.selectbox(t["micro"], ["Cultures pending", "Target organism identified"], index=0)
            s5.selectbox(t["source"], ["Under review", "Completed"], index=0)

    run = st.button(t["run"], type="primary", use_container_width=True)
    if run:
        if not st.session_state.a_id or not st.session_state.b_id:
            st.error(t["need_selection"])
        else:
            started = time.perf_counter()
            try:
                with st.spinner(t["running"]):
                    use_live = live_llm_enabled() and bool(_secret("DEEPSEEK_API_KEY") or _secret("HUANYU_BULK_API_KEY"))
                    agent = get_live_agent() if use_live else get_offline_agent()
                    report = agent.evaluate(
                        st.session_state.a_id,
                        st.session_state.b_id,
                        list(st.session_state.factors),
                        case_id="sage_public_demo",
                        top_k=8,
                    )
                elapsed_ms = (time.perf_counter() - started) * 1000
                st.session_state.last_report = report
                st.session_state.last_sig = (
                    st.session_state.a_id,
                    st.session_state.b_id,
                    tuple(st.session_state.factors),
                )
                st.session_state.just_ran = True
                st.session_state.eval_error = ""
                st.session_state.last_elapsed_ms = elapsed_ms
                st.rerun()
            except FileNotFoundError:
                st.session_state.eval_error = t["missing"]
            except Exception:
                st.session_state.eval_error = t["error"]

    if st.session_state.eval_error:
        st.error(st.session_state.eval_error)

    report = st.session_state.last_report
    if report is None:
        st.markdown(f"<div class='sage-footer'>{html.escape(t['footer'])}<br>{html.escape(t['disclaimer'])}</div>", unsafe_allow_html=True)
        return

    tabs = st.tabs([
        t["tab_mech"], t["tab_rules"], t["tab_ev"], t["tab_report"], t["tab_lib"], t["tab_method"],
    ])

    with tabs[0]:
        if report.risk_assessment.signals:
            for signal in report.risk_assessment.signals:
                st.markdown(f"**{signal.rule_id}** · {signal.risk_type}")
                st.write(signal.rationale)
                if signal.recommendation:
                    st.info(signal.recommendation)
        else:
            st.warning(t["no_signal"])
        st.caption(str(report.metadata.get("arbiter_text", "")))

    with tabs[1]:
        if not report.risk_assessment.signals:
            st.warning(t["no_signal"])
        for signal in report.risk_assessment.signals:
            meta = RISK_META[signal.risk_level.value]
            st.markdown(f"{meta['icon']} **{signal.rule_id}** · {signal.risk_level.value.upper()}")
            st.write(signal.rationale)

    with tabs[2]:
        st.caption(f"{t['retrieval']}: {report.metadata.get('retrieval_backend', 'bm25')}")
        st.caption(t["evidence_used"])
        if not report.evidence:
            st.info("—")
        for item in report.evidence:
            with st.expander(f"{item.evidence_id} · {item.title}", expanded=False):
                st.write(item.text)
                links = []
                p_url = pmid_link(item.pmid)
                d_url = doi_link(item.doi)
                if p_url:
                    links.append(f"[{t['pmid']} {item.pmid}]({p_url})")
                if d_url:
                    links.append(f"[{t['doi']} {item.doi}]({d_url})")
                if links:
                    st.markdown(" · ".join(links))
                elif item.citation_hint:
                    st.caption(item.citation_hint)

    with tabs[3]:
        st.markdown(report.report_text)
        stem = _safe_filename(f"sage_{report.metadata.get('entity_a_id')}_{report.metadata.get('entity_b_id')}")
        c1, c2 = st.columns(2)
        c1.download_button(t["download_md"], report.report_text, file_name=f"{stem}.md", mime="text/markdown")
        payload = json.loads(report.model_dump_json())
        c2.download_button(
            t["download_json"],
            json.dumps(payload, ensure_ascii=False, indent=2),
            file_name=f"{stem}.json",
            mime="application/json",
        )

    with tabs[4]:
        try:
            rules, pf_rules = load_rule_library()
        except Exception:
            st.error(t["missing"])
            rules, pf_rules = [], {}
        st.markdown(f"#### {t['rule_lib']} ({len(rules)})")
        for rule in rules:
            st.markdown(f"**{rule.get('id', '')}** · {str(rule.get('severity', '')).upper()}")
            st.write(rule.get("rationale", ""))
            cites = rule.get("citations") or []
            if cites:
                st.caption(" / ".join(str(c) for c in cites))
        st.markdown(f"#### {t['pf_lib']} ({len(pf_rules)})")
        zh_names = load_zh_names()
        for name, rule in pf_rules.items():
            title = zh_names.get(name, name) if lang == "zh" else name
            st.markdown(f"**{title}**")
            st.write(rule.get("rationale", ""))

    with tabs[5]:
        st.markdown(f"#### {t['arch']}")
        st.write(t["arch_body"])
        st.markdown(f"#### {t['limits']}")
        st.write(t["limits_body"])
        try:
            counts = kb_counts()
            st.markdown(f"#### {t['kb']}")
            k1, k2, k3 = st.columns(3)
            k1.metric("Focus entities", counts["a"])
            k2.metric("Comorbidities", counts["b"])
            k3.metric("Evidence chunks", counts["chunks"])
        except Exception:
            st.error(t["missing"])
        st.caption(t["citation"])
        st.caption("Original research prototype by the SAGE study team. License: Apache-2.0.")

    st.markdown(
        f"<div class='sage-footer'>{html.escape(t['footer'])}<br>{html.escape(t['disclaimer'])}</div>",
        unsafe_allow_html=True,
    )


if __name__ == "__main__":
    main()
