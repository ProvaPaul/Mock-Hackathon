"""
QueueStorm Mock Preliminary - Rules-based ticket classifier.

Design notes:
- No LLM dependency, no GPU, no external API calls -> deterministic, fast,
  free, and immune to network/rate-limit failures during grading.
- Phishing / social-engineering detection runs FIRST and short-circuits
  everything else, because it is the highest-stakes case and the safety
  rule (never echo back PIN/OTP/etc.) must always apply to it.
- Keyword lists cover common English AND Banglish/Bengali-transliterated
  terms, since real bKash-style tickets arrive in 'mixed' locale.
"""

import re
from typing import Optional


# ---------------------------------------------------------------------------
# Keyword banks
# ---------------------------------------------------------------------------

PHISHING_PATTERNS = [
    r"\botp\b", r"\bpin\b", r"\bpassword\b", r"\bpasscode\b",
    r"\bcard number\b", r"\bcvv\b", r"\bverification code\b",
    r"\bverify code\b", r"\bsecurity code\b",
    r"asking (for|my) (otp|pin|password|code)",
    r"called asking", r"is this (really|truly) bkash",
    r"is that bkash", r"claims? to be bkash", r"pretend(ing)? to be bkash",
    r"won a lottery", r"prize money", r"lottery winner",
    r"share (my|your) (otp|pin|password|code|card)",
    r"\bscam\b", r"\bfraudulent call\b", r"\bfake call\b", r"\bfake agent\b",
]

WRONG_TRANSFER_PATTERNS = [
    r"wrong number", r"wrong recipient", r"sent .* wrong",
    r"sent to the wrong", r"transferred .* wrong",
    r"wrong account", r"sent money to .* by mistake",
    r"sent .* mistake", r"vul number", r"ভুল নাম্বার",
]

PAYMENT_FAILED_PATTERNS = [
    r"payment failed", r"transaction failed", r"failed but balance",
    r"balance deducted", r"money deducted", r"taka (was |got )?(cut|deducted)",
    r"deducted but", r"transaction (was )?unsuccessful",
    r"payment (was )?unsuccessful", r"failed transaction",
    r"cash out failed", r"recharge failed",
]

REFUND_PATTERNS = [
    r"refund", r"changed my mind", r"want.* money back",
    r"cancel.* (order|payment|transaction)", r"return (my|the) money",
    r"reverse (the|my) (payment|transaction)",
]

CRITICAL_HINT_PATTERNS = [
    r"\burgent\b", r"\bemergency\b", r"\bimmediately\b", r"\bright now\b",
    r"\ball my (money|savings)\b", r"\bentire balance\b", r"\bhacked\b",
    r"\bunauthorized\b", r"\bsomeone accessed my account\b",
]

HIGH_AMOUNT_THRESHOLD = 2000  # BDT - amounts at/above this nudge severity up


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _matches_any(text: str, patterns: list) -> bool:
    return any(re.search(p, text, re.IGNORECASE) for p in patterns)


def _extract_amount(text: str) -> Optional[int]:
    """Pull the first plausible BDT amount out of free text, if any."""
    match = re.search(r"(\d{2,7})(?:\s*(?:taka|tk|bdt))?", text, re.IGNORECASE)
    if match:
        try:
            return int(match.group(1))
        except ValueError:
            return None
    return None


def _build_summary(case_type: str, amount: Optional[int]) -> str:
    """Build a short, neutral, two-sentence-max summary. Never asks for
    or repeats sensitive data, regardless of what the customer wrote."""
    amount_phrase = f" of approximately {amount} BDT" if amount else ""

    summaries = {
        "wrong_transfer": (
            f"Customer reports sending a transfer{amount_phrase} to an "
            f"incorrect recipient and is requesting recovery assistance."
        ),
        "payment_failed": (
            f"Customer reports a failed transaction{amount_phrase} where "
            f"the balance may have been deducted without completion."
        ),
        "refund_request": (
            "Customer is requesting a refund for a recent transaction."
        ),
        "phishing_or_social_engineering": (
            "Customer reports a suspicious contact attempting to obtain "
            "sensitive account information. Flagged for fraud review."
        ),
        "other": (
            "Customer reported a general service issue requiring review."
        ),
    }
    return summaries.get(case_type, summaries["other"])


def _safety_check(summary: str) -> str:
    """Hard guard: strip the summary down to a safe fallback if it somehow
    contains sensitive terms. This should never trigger given the templates
    above, but it protects against future edits introducing a leak."""
    banned = [r"\botp\b", r"\bpin\b", r"\bpassword\b", r"\bcard number\b", r"\bcvv\b"]
    if _matches_any(summary, banned):
        return "Customer reported an account issue requiring review."
    return summary


# ---------------------------------------------------------------------------
# Main classification entrypoint
# ---------------------------------------------------------------------------

def classify_ticket(message: str) -> dict:
    text = message.strip()
    amount = _extract_amount(text)

    # 1. Phishing / social engineering always takes priority.
    if _matches_any(text, PHISHING_PATTERNS):
        case_type = "phishing_or_social_engineering"
        severity = "critical"
        department = "fraud_risk"
        confidence = 0.9
        human_review_required = True

    # 2. Wrong transfer.
    elif _matches_any(text, WRONG_TRANSFER_PATTERNS):
        case_type = "wrong_transfer"
        department = "dispute_resolution"
        if amount and amount >= HIGH_AMOUNT_THRESHOLD:
            severity = "high"
        else:
            severity = "high" if _matches_any(text, CRITICAL_HINT_PATTERNS) else "high"
        confidence = 0.85

    # 3. Payment failed.
    elif _matches_any(text, PAYMENT_FAILED_PATTERNS):
        case_type = "payment_failed"
        department = "payments_ops"
        severity = "high"
        confidence = 0.85

    # 4. Refund request.
    elif _matches_any(text, REFUND_PATTERNS):
        case_type = "refund_request"
        # Heuristic: "changed my mind" / voluntary cancellation -> low,
        # routed to customer_support. Anything implying dispute/error
        # stays with dispute_resolution.
        if _matches_any(text, [r"changed my mind", r"by mistake", r"don.?t want"]):
            severity = "low"
            department = "customer_support"
        else:
            severity = "medium"
            department = "dispute_resolution"
        confidence = 0.75

    # 5. Fallback bucket.
    else:
        case_type = "other"
        department = "customer_support"
        severity = "low"
        confidence = 0.6

    # Escalate severity if urgent/critical language is present, regardless
    # of case_type (except phishing, already critical above).
    if case_type != "phishing_or_social_engineering" and _matches_any(text, CRITICAL_HINT_PATTERNS):
        severity = "critical"

    human_review_required = severity == "critical" or case_type == "phishing_or_social_engineering"

    summary = _safety_check(_build_summary(case_type, amount))

    return {
        "case_type": case_type,
        "severity": severity,
        "department": department,
        "agent_summary": summary,
        "human_review_required": human_review_required,
        "confidence": round(confidence, 2),
    }
