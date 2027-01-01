from __future__ import annotations

import re

# High-risk secrets that must never be saved or sent to cloud
_SECRET_KEYWORD_RE = re.compile(
    r"\b(otp|ओटीपी|password|पासवर्ड|passcode|pin|पिन|cvv|बैंक खाता|bank account|ifsc|secret key|api key)\b",
    re.IGNORECASE,
)

# PII patterns scrubbed before cloud requests
_EMAIL_RE = re.compile(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}")
_CARD_OR_AADHAAR_RE = re.compile(r"\b(?:\d[ -]*?){12,16}\b")
_PHONE_IN_RE = re.compile(r"(?:\+91[\s-]?)?[6-9]\d{9}\b")
_OTP_PIN_VALUE_RE = re.compile(r"\b(otp|ओटीपी|pin|पिन)\s*[:=\-]?\s*\d{4,8}\b", re.IGNORECASE)
_PAN_RE = re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b")


def detect_secret(text: str) -> bool:
    if _SECRET_KEYWORD_RE.search(text) and re.search(r"\d{3,}|[:=]\s*\S{4,}", text):
        return True
    if re.search(r"(sk-[a-zA-Z0-9]{16,}|sk_[a-zA-Z0-9_]{20,}|AIza[0-9A-Za-z\-_]{20,})", text):
        return True
    return False


def scrub_pii(text: str) -> tuple[str, list[str]]:
    masked = text
    found: list[str] = []

    if _EMAIL_RE.search(masked):
        masked = _EMAIL_RE.sub("[ईमेल छिपाया गया]", masked)
        found.append("ईमेल")

    if _OTP_PIN_VALUE_RE.search(masked):
        masked = _OTP_PIN_VALUE_RE.sub(r"\1 [छिपाया गया]", masked)
        found.append("OTP/PIN")

    if _CARD_OR_AADHAAR_RE.search(masked):
        masked = _CARD_OR_AADHAAR_RE.sub("[संवेदनशील अंक छिपाए गए]", masked)
        found.append("कार्ड/आधार अंक")

    if _PHONE_IN_RE.search(masked):
        masked = _PHONE_IN_RE.sub("[फ़ोन छिपाया गया]", masked)
        found.append("फ़ोन नंबर")

    if _PAN_RE.search(masked):
        masked = _PAN_RE.sub("[PAN छिपाया गया]", masked)
        found.append("PAN")

    return masked, found
