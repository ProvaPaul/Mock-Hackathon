"""
QueueStorm Warmup - Mock Preliminary
FastAPI service exposing /health and /sort-ticket.

Run locally:
    uvicorn app.main:app --host 0.0.0.0 --port 8000

Run in production (see Procfile / render.yaml):
    uvicorn app.main:app --host 0.0.0.0 --port $PORT
"""

from typing import Optional, Literal

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from app.classifier import classify_ticket

app = FastAPI(
    title="QueueStorm Ticket Sorter",
    description="Classifies bKash-style CRM support tickets.",
    version="1.0.0",
)


# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------

class TicketRequest(BaseModel):
    ticket_id: str = Field(..., min_length=1)
    channel: Optional[Literal["app", "sms", "call_center", "merchant_portal"]] = None
    locale: Optional[Literal["bn", "en", "mixed"]] = None
    message: str = Field(..., min_length=1)


class TicketResponse(BaseModel):
    ticket_id: str
    case_type: Literal[
        "wrong_transfer",
        "payment_failed",
        "refund_request",
        "phishing_or_social_engineering",
        "other",
    ]
    severity: Literal["low", "medium", "high", "critical"]
    department: Literal[
        "customer_support", "dispute_resolution", "payments_ops", "fraud_risk"
    ]
    agent_summary: str
    human_review_required: bool
    confidence: float


class HealthResponse(BaseModel):
    status: str
    service: str


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@app.get("/health", response_model=HealthResponse)
def health():
    return HealthResponse(status="ok", service="queuestorm-ticket-sorter")


@app.post("/sort-ticket", response_model=TicketResponse)
def sort_ticket(payload: TicketRequest):
    if not payload.message.strip():
        raise HTTPException(status_code=400, detail="message must not be empty")

    result = classify_ticket(payload.message)

    return TicketResponse(
        ticket_id=payload.ticket_id,
        case_type=result["case_type"],
        severity=result["severity"],
        department=result["department"],
        agent_summary=result["agent_summary"],
        human_review_required=result["human_review_required"],
        confidence=result["confidence"],
    )
