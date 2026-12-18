"""Secret detection and redaction for logs, AI prompts, and reports."""

import math
import re
from dataclasses import dataclass


@dataclass(frozen=True)
class SecretMatch:
    """Detected secret occurrence with redacted metadata."""

    secret_type: str
    line_number: int
    masked_preview: str


SECRET_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("AWS_ACCESS_KEY", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("GITHUB_TOKEN", re.compile(r"\b(ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9_]{20,255}\b")),
    ("GITHUB_FINE_GRAINED", re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,255}\b")),
    ("OPENAI_KEY", re.compile(r"\bsk-[A-Za-z0-9\-_]{20,}\b")),
    ("GOOGLE_API_KEY", re.compile(r"\bAIza[0-9A-Za-z\-_]{35}\b")),
    ("JWT_TOKEN", re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b")),
    (
        "PRIVATE_KEY_BLOCK",
        re.compile(
            r"-----BEGIN (?:RSA |EC |DSA |OPENSSH )?PRIVATE KEY-----[\s\S]*?-----END (?:RSA |EC |DSA |OPENSSH )?PRIVATE KEY-----"
        ),
    ),
    (
        "DB_URI_CREDENTIALS",
        re.compile(r"(?:postgres(?:ql)?|mysql|mongodb(?:\+srv)?|redis)://[^:\s]+:[^@\s]+@[^\s'\"]+"),
    ),
    (
        "HARDCODED_SECRET_ASSIGNMENT",
        re.compile(
            r"(?i)\b(api_key|apikey|secret_key|client_secret|access_token|auth_token|password|passwd|pwd|private_key)\b\s*[:=]\s*['\"]([^'\"]{8,})['\"]"
        ),
    ),
]


def _shannon_entropy(value: str) -> float:
    """Compute Shannon entropy in bits per character."""
    if not value:
        return 0.0
    freq = {ch: value.count(ch) / len(value) for ch in set(value)}
    return -sum(p * math.log2(p) for p in freq.values())


def redact_secrets(text: str) -> tuple[str, list[SecretMatch]]:
    """Redact known secret patterns and return sanitized text plus match list."""
    if not text:
        return text, []

    matches: list[SecretMatch] = []
    redacted = text

    for secret_type, pattern in SECRET_PATTERNS:
        def _replace(m: re.Match[str], stype: str = secret_type) -> str:
            line_num = text[: m.start()].count("\n") + 1
            raw = m.group(0)
            if stype == "HARDCODED_SECRET_ASSIGNMENT":
                key_name = m.group(1)
                secret_val = m.group(2)
                if secret_val.lower() in {"changeme", "password", "your_api_key", "example", "placeholder"}:
                    return raw
                masked = f"{secret_val[:2]}***{secret_val[-2:]}" if len(secret_val) > 4 else "***"
                matches.append(SecretMatch(secret_type=stype, line_number=line_num, masked_preview=masked))
                return f'{key_name}="[REDACTED:{stype}]"'

            masked = f"{raw[:4]}***{raw[-2:]}" if len(raw) > 8 else "***"
            matches.append(SecretMatch(secret_type=stype, line_number=line_num, masked_preview=masked))
            return f"[REDACTED:{stype}]"

        redacted = pattern.sub(_replace, redacted)

    return redacted, matches


def is_high_entropy_secret(candidate: str, threshold: float = 4.2) -> bool:
    """Detect high-entropy token strings (>=20 chars) likely to be secrets."""
    if len(candidate) < 20 or " " in candidate:
        return False
    return _shannon_entropy(candidate) >= threshold
