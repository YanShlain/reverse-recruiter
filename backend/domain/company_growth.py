"""Company-wide 2-year headcount growth from the LinkedIn Premium insights block of a job text."""

import re

_MIN_PCT = -100.0
_MAX_PCT = 10000.0
_INSIGHTS_MARKER = "Exclusive Job Seeker Insights"

# Line-anchored: "<N>%", "Company-wide", "2 year growth" on consecutive non-blank lines
# (blank lines allowed between). Linear: every repeat is delimited by "\n", digits are bounded.
_GROWTH_RE = re.compile(
    r"^[ \t]*([-−+]?\d{1,5}(?:\.\d{1,2})?)%[ \t\r]*\n"
    r"(?:[ \t\r]*\n)*[ \t]*Company-wide[ \t\r]*\n"
    r"(?:[ \t\r]*\n)*[ \t]*2 year growth",
    re.MULTILINE,
)


def parse_company_growth(text: str) -> float | None:
    """Company-wide growth in percent, or None (no block, function growth, out of range)."""
    m = _GROWTH_RE.search(text)
    if m is None:
        return None
    value = float(m.group(1).replace("−", "-"))
    # Out-of-range numbers are treated as unreadable, never clamped.
    return value if _MIN_PCT <= value <= _MAX_PCT else None


def has_premium_insights(text: str) -> bool:
    return _INSIGHTS_MARKER in text or parse_company_growth(text) is not None


def is_fast_growing(pct: float | None, threshold: float) -> bool:
    return pct is not None and pct >= threshold
