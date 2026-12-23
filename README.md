# SAGE — Sepsis foci × Comorbidity Adverse-risk Guided Engine

**SAGE** is a research decision-support prototype that screens interactions between a suspected **sepsis infection focus** and a **coexisting comorbidity**. This repository is the public **offline research demo**, not a clinically validated diagnostic system.

> 脓毒症感染灶 × 合并症科研风险筛查演示站。仅供科研演示，不构成医疗建议，不用于真实患者诊疗。

- License: Apache-2.0
- Original study team / SAGE research prototype
- Python **3.11+** required (`enum.StrEnum`)

## What this demo does

Visitors can:

1. Select or search one of 30 infection foci
2. Select or search one of 40 comorbidities
3. Choose patient modifiers used by the rule engine
4. Run an offline assessment
5. Review risk level, matched rules, mechanisms, and local literature evidence
6. Download Markdown / JSON reports
7. Browse the rule library, methods, and limitations

Default mode is **offline rules + local BM25 evidence retrieval**. Live LLM and LightRAG are disabled.

This demo does **not** extract diagnoses from free-text clinical notes. Choose a standard infection focus and comorbidity. Do not enter patient names, national IDs, or medical record numbers.

## Local start

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run app/streamlit_app.py
```

The library resolves `configs/`, `data/seed/`, and evidence paths from the repository root, so startup does not depend on the current working directory.

## Tests

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest -q
```

The suite includes the original rule-engine tests, bilingual resolution, foreign-cwd loading, evidence-trace consistency, and a 30×40 = 1200 pair smoke test.

## Secrets

Copy `.env.example` or `.streamlit/secrets.toml.example` only as a template. Real values belong in the deployment platform secret store.

| Name | Default | Purpose |
|---|---|---|
| `ENABLE_LIVE_LLM` | `false` | Public visitors cannot spend a server LLM quota |
| `DEEPSEEK_API_KEY` | empty | Used only if live mode is later enabled by the operator |
| `SAGE_ACCESS_PASSWORD` | empty | Optional shared password gate |

Visitor-supplied API keys are not accepted and are never written to `os.environ`.

## Deploy

See [DEPLOYMENT.md](DEPLOYMENT.md). Streamlit Community Cloud entrypoint: `app/streamlit_app.py`, Python 3.11.

Public demo (password / invited access): https://luan-louis-sage-appstreamlit-app-sb5mlt.streamlit.app

## Known limitations

- Research demo only; not for clinical care
- Rule confidence index is a heuristic, not a calibrated clinical probability
- Clinical snapshot fields (blood pressure, vasopressors, microbiology, source control) are display-only
- Pregnancy and pediatric modifiers are listed because they exist in the rule library; they fire only for the flag combinations defined in `configs/rules.yaml`
- LightRAG is unavailable in this package because `data/processed/lightrag_index` is not shipped
- The production rule library currently has no LOW-severity interaction rules; unmatched pairs return UNKNOWN
- Streamlit Community Cloud cannot fully customize HTTP security headers

## Citation

If you use SAGE, cite the manuscript (preprint in preparation) and:

Guo, Z.; Xia, L.; Yu, Y.; Ao, T.; Huang, C. **LightRAG: Simple and Fast Retrieval-Augmented Generation.** Findings of EMNLP 2025. https://github.com/HKUDS/LightRAG
