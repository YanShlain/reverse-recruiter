"""Company size from the "About the company" block of a LinkedIn job posting.

The block reads like "201-500 employees · 208 on LinkedIn": a size bucket LinkedIn
shows for the company, then how many members list the company as their employer.
"""

import re

_SIZE = re.compile(
    r"(?P<bucket>\d[\d,]*\s*(?:-\s*\d[\d,]*|\+))\s+employees"
    r"(?:\W{0,40}?(?P<on_li>\d[\d,]*)\s+on LinkedIn)?",
    re.IGNORECASE,
)


def parse_company_size(text: str) -> tuple[str | None, int | None]:
    """Return (size bucket like "201-500", employees on LinkedIn) or (None, None)."""
    m = _SIZE.search(text or "")
    if not m:
        return None, None
    bucket = re.sub(r"\s+", "", m.group("bucket"))
    on_li = m.group("on_li")
    return bucket, int(on_li.replace(",", "")) if on_li else None
