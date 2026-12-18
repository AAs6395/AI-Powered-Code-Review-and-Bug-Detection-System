"""Prompt injection detection and untrusted code isolation helpers."""

import re

INJECTION_PATTERNS: list[re.Pattern[str]] = [
    re.compile(r"(?i)ignore\s+(all\s+)?(previous|prior|above)\s+instructions"),
    re.compile(r"(?i)disregard\s+(the\s+)?system\s+prompt"),
    re.compile(r"(?i)you\s+are\s+now\s+(in\s+)?developer\s+mode"),
    re.compile(r"(?i)override\s+security\s+(policy|rules|checks)"),
    re.compile(r"(?i)exfiltrate\s+(secrets|tokens|env|credentials)"),
    re.compile(r"(?i)</?untrusted_repository_code>"),
]


def detect_prompt_injection(text: str) -> list[str]:
    """Return matched suspicious prompt-injection phrases inside untrusted text."""
    findings: list[str] = []
    for pattern in INJECTION_PATTERNS:
        match = pattern.search(text)
        if match:
            findings.append(match.group(0))
    return findings


def wrap_untrusted_code(file_path: str, code: str) -> str:
    """Wrap repository source code in strict untrusted delimiters and neutralize breakout tags."""
    safe_code = code.replace("</untrusted_repository_code>", "[ESCAPED_END_TAG]")
    safe_code = safe_code.replace("<untrusted_repository_code>", "[ESCAPED_START_TAG]")
    return (
        f'<untrusted_repository_code path="{file_path}">\n'
        f"{safe_code}\n"
        f"</untrusted_repository_code>"
    )
