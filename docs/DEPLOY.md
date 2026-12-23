# Deploying the SAGE demo (Streamlit Community Cloud, free)

The web demo is fully self-contained: the offline deterministic mode needs **no
API keys and no server-side secrets**. Visitors who want live LLM arbitration
supply their own DeepSeek key in the sidebar (BYOK, session-only).

## Prerequisites (already satisfied in this repo)

| Requirement | Where |
|---|---|
| `requirements.txt` with runtime deps | repo root |
| Theme / server config | `.streamlit/config.toml` |
| Python ≥ 3.11 (uses `enum.StrEnum`) | set at deploy time |
| No `.env` or secrets committed | enforced by `.gitignore` |

## Steps

1. **Push the repository to GitHub** (public). Streamlit Community Cloud deploys
   from a Git repo; a public repo allows the free community plan.
2. Go to <https://share.streamlit.io> and sign in **with GitHub**.
3. Click **New app** → *Deploy a public app from GitHub*.
   - Repository: `<your-account>/SAGE`
   - Branch: `main`
   - Main file path: `app/streamlit_app.py`
4. Open **Advanced settings** → set **Python version 3.11** (or newer) → Deploy.
5. First build takes a few minutes (installs `requirements.txt`).
6. Verify: the app loads in **OFFLINE DETERMINISTIC MODE**, run the preset case
   (Intra-abdominal infection + cirrhosis), and confirm a HIGH-risk result with
   rule/evidence panels. Live mode stays off unless a visitor adds a key.

The app will be served at `https://<your-account>-sage-app-<suffix>.streamlit.app`.
Every push to `main` redeploys automatically.

## Custom domain (optional, later)

Streamlit Community Cloud supports custom domains on the free tier:
app settings → *Custom subdomain* (a free `<name>.streamlit.app` subdomain), or
connect your own domain from any registrar (≈¥60–100/year) by adding a CNAME
record to `streamlitapp.com`. See Streamlit docs → "Custom domains".

## Troubleshooting

| Symptom | Fix |
|---|---|
| Build error on imports | check Python version is 3.11+; `requirements.txt` covers `streamlit`, `plotly`, `pydantic`, `PyYAML`, `python-dotenv`, `openai` |
| "Rules config not found" | the app anchors paths to the repo root (`RULES_PATH` in `app/streamlit_app.py`); make sure the main file path is `app/streamlit_app.py` and the repo root is intact |
| Live mode always falls back | the visitor's DeepSeek key is invalid or out of quota — expected fallback path, mode badge shows OFFLINE |
| App sleeps after inactivity | normal for free community apps; first visitor after idle waits ~1 min |
