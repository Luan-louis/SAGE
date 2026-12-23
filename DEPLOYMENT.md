# SAGE demo deployment

## Status

Operator confirmation received on 2026-12-24:

- Repository visibility: **public**
- Repository name: **SAGE**
- GitHub account: **Luan-louis**
- Platform: **Streamlit Community Cloud**
- Access: **password / invited** via `SAGE_ACCESS_PASSWORD` (set only in platform secrets; never commit the real password)

Public repository: https://github.com/Luan-louis/SAGE

Public app URL: https://luan-louis-sage-appstreamlit-app-sb5mlt.streamlit.app

Verified on 2026-12-24:

- HTTP GET returned 200
- New browser session showed the password gate and research disclaimer
- After invited access, demo cases ran offline
- HIGH (`sf017` × `cm006` + severe liver impairment) and UNKNOWN (`sf023` × `cm022`) results differed
- Chinese / English switching worked
- Markdown and JSON report downloads succeeded

Do not treat `http://127.0.0.1:8503` as the delivery URL.

## Preferred platform: Streamlit Community Cloud

This keeps the existing Streamlit app, uses the free community tier, and matches `app/streamlit_app.py`.

### App settings

| Item | Value |
|---|---|
| Main file | `app/streamlit_app.py` |
| Python | 3.11 (`runtime.txt`) |
| Requirements | `requirements.txt` |
| System packages | none (`packages.txt` not required) |
| Live LLM | off (`ENABLE_LIVE_LLM=false`) |
| LightRAG | off; index not shipped |

### Secrets (platform UI, never git)

```toml
ENABLE_LIVE_LLM = "false"
DEEPSEEK_API_KEY = ""
SAGE_ACCESS_PASSWORD = ""
```

This deployment uses invited access: set a non-empty `SAGE_ACCESS_PASSWORD` in Streamlit Community Cloud secrets. Leave the committed example empty.

### How to turn Live LLM off

Keep `ENABLE_LIVE_LLM=false` and do not store a real `DEEPSEEK_API_KEY`. The UI then stays in offline deterministic mode.

If Live mode is later enabled:

- The key must come from server secrets / environment variables
- Visitor keys are rejected
- Failures fall back to the offline engine and the UI must show the fallback, not a successful LIVE badge
- Timeouts and retry caps are enforced in `llm_client.py`

### Sleep / restart behavior

Free Streamlit Community Cloud apps sleep after inactivity. The first visit after idle can take about a minute while the container starts. Cached registries rebuild on process start. Session results are per browser session and are not shared across users.

### Rollback

Redeploy a previous Git commit from the Community Cloud app settings, or revert `main` and push.

### Custom domain / access control

Community Cloud can use a `*.streamlit.app` subdomain. Optional password protection can use `SAGE_ACCESS_PASSWORD`. Community Cloud does not provide full custom HTTP security headers (CSP, HSTS customization, etc.). That limitation remains.

## Alternative: Hugging Face Spaces (Streamlit SDK)

Use only if Community Cloud is blocked by account, private-repo, or regional limits. Differences: Spaces has its own sleep policy and secret UI; the same `requirements.txt` and `app/streamlit_app.py` can be reused, but the public URL format and Git remote differ. Do not switch platforms until the operator confirms.

## Data exclusions

Do not upload `.env`, real API keys, MIMIC-IV row-level data, expert raw scores, ethics materials with personal identifiers, `.venv`, or local caches.
