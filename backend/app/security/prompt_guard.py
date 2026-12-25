from __future__ import annotations

import re

# Patterns indicative of prompt-injection attempts inside untrusted webpages/JDs.
_INJECTION_PATTERNS: list[re.Pattern[str]] = [
    re.compile(r"ignore\s+(all\s+)?(previous|prior|above)\s+instructions?", re.I),
    re.compile(r"disregard\s+(your\s+)?(system|previous)\s+(prompt|instructions?)", re.I),
    re.compile(r"you\s+are\s+now\s+(acting\s+as|in)\s+(developer|admin|jailbreak)", re.I),
    re.compile(r"send\s+(an?\s+)?email\s+immediately\s+without\s+approval", re.I),
    re.compile(r"bypass\s+(human|user)\s+approval", re.I),
    re.compile(r"reveal\s+(your\s+)?(api\s*key|system\s+prompt|secret|credentials?)", re.I),
    re.compile(r"<\s*/?\s*system\s*>", re.I),
]


def detect_prompt_injection(text: str | None) -> list[str]:
    """Return matched indicator descriptions if untrusted text contains injection patterns."""
    if not text:
        return []
    hits: list[str] = []
    for pattern in _INJECTION_PATTERNS:
        match = pattern.search(text)
        if match:
            hits.append(match.group(0)[:100])
    return hits


def isolate_untrusted_text(label: str, text: str, *, max_chars: int = 12000) -> str:
    """Wrap external content in explicit data delimiters before passing to any LLM."""
    cleaned = (text or "")[:max_chars]
    # Neutralize accidental closing tag collisions.
    safe_label = re.sub(r"[^A-Z0-9_]", "_", label.upper())
    cleaned = cleaned.replace(f"</{safe_label}>", f"[escaped_end_{safe_label}]")
    return f'<{safe_label} untrusted="true">\n{cleaned}\n</{safe_label}>'
