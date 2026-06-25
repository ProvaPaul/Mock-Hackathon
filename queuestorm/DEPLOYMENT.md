# Deployment Runbook — QueueStorm Ticket Sorter

This document lets anyone (organizer, grader, or teammate) deploy this
service from scratch, or replicate it locally if no live URL is available.

The service has **zero external dependencies** beyond Python — no database,
no API keys, no GPU, no secrets. That makes every path below short.

---

## 0. Prerequisites

- Python 3.11+ (3.12 used in development)
- `pip`
- Git
- A GitHub account (to push this repo, if not already pushed)

---

## 1. Local replication (no deployment platform needed)

This is the fastest way to verify the service works at all.

```bash
git clone <your-repo-url>
cd <repo-folder>

pip install -r requirements.txt
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Verify:

```bash
curl http://localhost:8000/health
# {"status":"ok","service":"queuestorm-ticket-sorter"}

curl -X POST http://localhost:8000/sort-ticket \
  -H "Content-Type: application/json" \
  -d '{"ticket_id":"T-001","message":"I sent 3000 to wrong number"}'
```

Run the automated test suite (validates all 5 public sample cases + safety rule):

```bash
pip install -r requirements-dev.txt
pytest -v
```

Expect `13 passed`.

---

## 2. Deploy to Render (recommended — simplest free option)

1. Push this repo to GitHub (public).
2. Go to [render.com](https://render.com) → **New** → **Web Service**.
3. Connect your GitHub repo.
4. Configure:
   - **Environment**: Python 3
   - **Build Command**: `pip install -r requirements.txt`
   - **Start Command**: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
   - **Instance Type**: Free
5. Click **Create Web Service**. Render assigns a public HTTPS URL like
   `https://your-service.onrender.com`.
6. Verify: `curl https://your-service.onrender.com/health`

No environment variables are required for this rules-based build. (If you
later swap in an LLM-based classifier, add the API key as an environment
variable in Render's dashboard — never commit it to the repo.)

> Render free tier sleeps after inactivity; first request after sleep may
> take a few seconds longer. Still well within the spec's 30s limit for
> `/sort-ticket` and 10s for `/health` under normal conditions, but ping
> `/health` once before grading starts if possible.

---

## 3. Deploy to Railway

1. Push repo to GitHub.
2. [railway.app](https://railway.app) → **New Project** → **Deploy from
   GitHub repo**.
3. Railway auto-detects Python; it will use the `Procfile`
   (`web: uvicorn app.main:app --host 0.0.0.0 --port $PORT`) automatically.
4. Once deployed, go to **Settings → Networking → Generate Domain** to get
   a public HTTPS URL.
5. Verify with `curl https://<your-app>.up.railway.app/health`.

---

## 4. Deploy to Fly.io (Docker-based)

```bash
# Install flyctl if you haven't: https://fly.io/docs/flyctl/install/
fly auth login
cd <repo-folder>
fly launch --no-deploy   # creates fly.toml, detects the Dockerfile
fly deploy
```

When prompted by `fly launch`:
- Choose any region close to you (e.g. `sin` for Singapore, closest to BD).
- Decline Postgres/Redis (not needed).

Fly will build the `Dockerfile` in this repo and assign a URL like
`https://your-app-name.fly.dev`.

Verify: `curl https://your-app-name.fly.dev/health`

---

## 5. Deploy via plain Docker (EC2, any VM, Poridhi Lab, etc.)

```bash
cd <repo-folder>
docker build -t queuestorm-sorter .
docker run -d -p 8000:8000 -e PORT=8000 queuestorm-sorter
```

If running on a VM/EC2 instance with a public IP:
1. Open inbound port 8000 (or put nginx/Caddy in front for HTTPS on 443).
2. For a quick HTTPS wrapper without configuring your own TLS certs, you
   can put the service behind a free reverse proxy like
   [Caddy](https://caddyserver.com/) (`caddy reverse-proxy --to localhost:8000`
   with a domain) or use a tunnel like `ngrok http 8000` for a temporary
   public HTTPS URL during grading.

Verify: `curl https://<your-domain-or-ngrok-url>/health`

---

## 6. Deploy to Vercel

Vercel's Python runtime is geared toward serverless functions rather than
long-running ASGI apps; if your team prefers Vercel, wrap `app/main.py` per
Vercel's [Python WSGI/ASGI guide](https://vercel.com/docs/functions/runtimes/python)
and add a `vercel.json` routing all paths to the FastAPI app. Given the
warmup round's time budget, **Render or Railway is the faster path** — only
pursue Vercel if your team is already standardized on it.

---

## 7. Smoke test checklist before submitting

Run this against your live URL before filling out the submission form:

```bash
BASE_URL="https://your-deployed-url"

curl -s -w "\n%{http_code}\n" "$BASE_URL/health"

curl -s -w "\n%{http_code}\n" -X POST "$BASE_URL/sort-ticket" \
  -H "Content-Type: application/json" \
  -d '{"ticket_id":"T-001","message":"I sent 3000 to wrong number"}'

curl -s -w "\n%{http_code}\n" -X POST "$BASE_URL/sort-ticket" \
  -H "Content-Type: application/json" \
  -d '{"ticket_id":"T-003","message":"Someone called asking my OTP, is that bKash?"}'
```

Expect:
- `/health` → `200`, within a couple seconds.
- Case 1 → `case_type: wrong_transfer`, `severity: high`.
- Case 3 → `case_type: phishing_or_social_engineering`, `severity: critical`,
  `human_review_required: true`.

If any of these fail on the live URL but pass locally, check:
- The platform's build logs for a failed `pip install`.
- That the start command actually binds to `0.0.0.0` and the platform's
  injected `$PORT` (not a hardcoded port).
- That no firewall/security-group rule is blocking inbound HTTPS.

---

## 8. Rollback / known issues

This is a stateless service with no database — "rollback" simply means
redeploying the previous Git commit on whichever platform you used. There
is no migration or data-loss risk.
