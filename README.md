# AI Integration Builder (prototype)

Paste API docs, get read-only integration code from an AI model, run automatic safety checks, review, test, then run in production in stages.

## Product flow (same in the Figma screens, the safeguards doc and this app)
| Flow step | Prototype section | Figma screen |
|---|---|---|
| 1 Paste docs link | Step 1 | 1 |
| 2-3 AI reads docs, writes code | Steps 2-3 | 2 |
| 4 Customer reviews | Step 4 (checks, tier, permissions, approval) | 3 |
| 5 Sandbox / test | Step 5 | 4 |
| 6 Production | Step 6 (staged rollout) | 5 |
| 7 Data to CloudEagle | Step 7 | 6 |

## Safeguards built (see the Safeguards doc, section 10)
Read-only and GET-only checks, secret scan, dangerous-function scan, docs grounding check, risk tiers (Low / Medium / High), permissions display, test caps, staged rollout, record-count reconciliation, masked logs, audit log with code version.

## Not built (production design only)
Mock servers, Docker isolation with network allow-list, secrets manager, encryption and retention, scheduled health checks.

## Run locally
    pip install -r requirements.txt
    export ANTHROPIC_API_KEY="your-key"
    streamlit run app.py

## Deploy free on Streamlit Community Cloud
1. Push this folder to a public GitHub repo (never commit your key; add `.env` and `.streamlit/secrets.toml` to `.gitignore`).
2. On share.streamlit.io, create an app from the repo, main file `app.py`.
3. In the app's Settings > Secrets add: `ANTHROPIC_API_KEY = "your-key"`.

## Files
- `app.py`  the screens, one section per product step
- `core.py` fetch docs, generate code, safety checks, tiers, runner
