"""Data minimisation: strip identifiers before anything is stored or sent to a model."""
import re

PATTERNS = [
    ("ACCOUNT_NUMBER", re.compile(r"\b\d{11,18}\b")),
    ("AADHAAR_LIKE", re.compile(r"\b\d{4}\s\d{4}\s\d{4}\b")),
    ("PHONE", re.compile(r"(?:\+91[\s-]?)?\b[6-9]\d{9}\b")),
    ("UPI_ID", re.compile(r"\b[\w.\-]{2,}@[a-z]{2,}\b", re.I)),
]

# Fields the worker never needs to achieve its Goal, so it never keeps them.
NEVER_STORE = {"phone", "account_number", "aadhaar", "address", "customer_names", "upi_id"}


def redact(text):
    for label, pat in PATTERNS:
        text = pat.sub(f"[{label}]", text)
    return text


def find_pii(text):
    return [label for label, pat in PATTERNS if pat.search(text)]
