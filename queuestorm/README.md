# QueueStorm Ticket Sorter — bKash SUST CSE Carnival 2026 (Mock Preliminary)

A small FastAPI service that classifies a single CRM customer support ticket
into a case type, severity, department, and a safe one-sentence summary —
and flags phishing/critical tickets for mandatory human review.

This is a **rules-based** solution (no LLM, no GPU). Classification is done
with keyword/regex pattern matching across English and common
Banglish/transliterated phrasing. This keeps the service fast, free,
deterministic, and immune to any external API failures during grading.

## Endpoints

| Method | Path           | Purpose                                      |
|--------|----------------|-----------------------------------------------|
| GET    | `/health`      | Health check                                  |
| POST   | `/sort-ticket` | Classify one CRM ticket, return structured JSON |

### `POST /sort-ticket` — request body

```json
{
  "ticket_id": "T-001",
  "channel": "app",
  "locale": "en",
  "message": "I sent 5000 taka to a wrong number this morning, please help me get it back"
}
```

`ticket_id` and `message` are required. `channel` and `locale` are optional
and currently unused by the classifier logic (reserved for future tuning).

### Response

```json
{
  "ticket_id": "T-001",
  "case_type": "wrong_transfer",
  "severity": "high",
  "department": "dispute_resolution",
  "agent_summary": "Customer reports sending a transfer of approximately 5000 BDT to an incorrect recipient and is requesting recovery assistance.",
  "human_review_required": false,
  "confidence": 0.85
}
```

## How classification works

1. **Phishing/social-engineering check runs first.** Any mention of OTP,
   PIN, password, card number, CVV, verification code, or scam-call
   language immediately classifies the ticket as
   `phishing_or_social_engineering`, severity `critical`, department
   `fraud_risk`, with `human_review_required: true`.
2. If not phishing, the message is checked against keyword/regex sets for
   **wrong transfer**, **payment failed**, and **refund request**, in that
   order, falling back to **other** if nothing matches.
3. **Severity escalation**: any ticket (other than phishing, already
   critical) containing urgency/crisis language ("urgent", "emergency",
   "hacked", "entire balance", "unauthorized", etc.) is escalated to
   `critical`, which also forces `human_review_required: true`.
4. **Safety rule enforcement**: `agent_summary` is always built from a
   fixed, neutral template per case type — it never copies the customer's
   raw text — so it can never accidentally ask for or repeat OTP, PIN,
   password, or card number. A second hardcoded guard (`_safety_check`)
   scans the generated summary as a backstop and replaces it with a
   generic safe fallback if any sensitive term is ever detected.

See [`app/classifier.py`](app/classifier.py) for the full pattern lists and
[`app/main.py`](app/main.py) for the FastAPI route definitions and
request/response schemas (enforced via Pydantic, matching the spec enums
exactly).

## Project structure

```
.
├── app/
│   ├── __init__.py
│   ├── main.py          # FastAPI app, routes, request/response schemas
│   └── classifier.py    # Rules-based classification engine
├── tests/
│   └── test_sample_cases.py   # Validates the 5 public sample cases from the task spec
├── requirements.txt
├── Procfile              # For Render/Railway-style platforms
├── Dockerfile             # For Fly/EC2/container-based platforms
├── DEPLOYMENT.md          # Step-by-step deploy + local replication runbook
└── README.md
```

## Run locally

```bash
pip install -r requirements.txt
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Then:

```bash
curl http://localhost:8000/health

curl -X POST http://localhost:8000/sort-ticket \
  -H "Content-Type: application/json" \
  -d '{"ticket_id":"T-001","message":"I sent 3000 to wrong number"}'
```

## Run tests

```bash
pip install -r requirements.txt -r requirements-dev.txt
pytest -v
```

## Deployment

See [`DEPLOYMENT.md`](DEPLOYMENT.md) for a full runbook covering Render,
Railway, Fly.io, and plain Docker/EC2 deployment, plus local replication
instructions for organizers who need to run this without a live URL.

## LLM usage

**No.** This solution is fully rules-based (regex/keyword matching). No LLM
API calls are made and no API key is required at runtime.

## Known limitations (warmup round, 1-hour scope)

- Keyword/regex matching will miss paraphrases or heavily misspelled input
  that don't match any listed pattern (falls back to `other`/`low`).
- Amount extraction (`_extract_amount`) is a naive first-number-in-text
  heuristic; it does not disambiguate from phone numbers, dates, etc. It's
  used only to enrich the summary text, not to drive classification logic.
- `channel` and `locale` fields are accepted and validated but not yet
  used to adjust classification — flagged as a natural next improvement.
