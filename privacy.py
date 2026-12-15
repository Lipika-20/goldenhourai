"""Privacy masking before any text is sent to the OpenAI API."""
import re
PATTERNS = [
    (re.compile(r"\b\d{4}\s?\d{4}\s?\d{4}\b"), "[ID]"),                 # Aadhaar-style
    (re.compile(r"(?:\+91[- ]?)?\b[6-9]\d{9}\b"), "[PHONE]"),
    (re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+"), "[EMAIL]"),
    (re.compile(r"(?i)\b(my name is|i am|i'm|name is|patient is)\s+[A-Z][a-z]+(\s[A-Z][a-z]+)?"), r"\1 [NAME]"),
]
def mask(text):
    for p, r in PATTERNS: text = p.sub(r, text)
    return text
