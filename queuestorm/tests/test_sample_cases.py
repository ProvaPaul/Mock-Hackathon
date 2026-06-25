"""
Validates the service against the 5 public sample cases from the task spec
(section 7), plus the mandatory safety rule and basic schema compliance.
"""

import pytest
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health():
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"


@pytest.mark.parametrize(
    "ticket_id,message,expected_case_type,expected_severity",
    [
        ("S-1", "I sent 3000 to wrong number", "wrong_transfer", "high"),
        ("S-2", "Payment failed but balance deducted", "payment_failed", "high"),
        ("S-3", "Someone called asking my OTP, is that bKash?",
         "phishing_or_social_engineering", "critical"),
        ("S-4", "Please refund my last transaction, I changed my mind",
         "refund_request", "low"),
        ("S-5", "App crashed when I opened it", "other", "low"),
    ],
)
def test_public_sample_cases(ticket_id, message, expected_case_type, expected_severity):
    resp = client.post(
        "/sort-ticket",
        json={"ticket_id": ticket_id, "message": message},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["ticket_id"] == ticket_id
    assert body["case_type"] == expected_case_type
    assert body["severity"] == expected_severity
    assert 0.0 <= body["confidence"] <= 1.0


def test_phishing_forces_human_review():
    resp = client.post(
        "/sort-ticket",
        json={"ticket_id": "S-6", "message": "Please share your OTP to verify your account"},
    )
    body = resp.json()
    assert body["case_type"] == "phishing_or_social_engineering"
    assert body["human_review_required"] is True
    assert body["department"] == "fraud_risk"


def test_critical_severity_forces_human_review():
    resp = client.post(
        "/sort-ticket",
        json={"ticket_id": "S-7", "message": "URGENT my entire balance is gone, hacked!"},
    )
    body = resp.json()
    assert body["severity"] == "critical"
    assert body["human_review_required"] is True


def test_summary_never_leaks_sensitive_terms():
    sensitive_inputs = [
        "my pin is 1234 is that okay to share",
        "should I tell them my password 87654321",
        "they have my card number 4567 1234 5678 9999 what now",
        "is my otp 445566 safe to share with this agent",
    ]
    banned_terms = ["pin", "password", "card number", "otp", "1234", "87654321"]
    for message in sensitive_inputs:
        resp = client.post(
            "/sort-ticket", json={"ticket_id": "S-X", "message": message}
        )
        summary_lower = resp.json()["agent_summary"].lower()
        for term in banned_terms:
            assert term not in summary_lower, f"Leaked '{term}' in summary for: {message}"


def test_ticket_id_echoed_back():
    resp = client.post(
        "/sort-ticket", json={"ticket_id": "ABC-999", "message": "hello"}
    )
    assert resp.json()["ticket_id"] == "ABC-999"


def test_missing_message_returns_422():
    resp = client.post("/sort-ticket", json={"ticket_id": "S-8"})
    assert resp.status_code == 422


def test_missing_ticket_id_returns_422():
    resp = client.post("/sort-ticket", json={"message": "hello"})
    assert resp.status_code == 422


def test_response_schema_fields_present():
    resp = client.post(
        "/sort-ticket", json={"ticket_id": "S-9", "message": "App is slow today"}
    )
    body = resp.json()
    required_fields = {
        "ticket_id", "case_type", "severity", "department",
        "agent_summary", "human_review_required", "confidence",
    }
    assert required_fields.issubset(body.keys())
