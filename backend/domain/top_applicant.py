"""LinkedIn's "You'd be a top applicant" tag, read from the search results page text.

LinkedIn computes it for the signed-in Premium account. The page text carries no job ids,
so a tagged card is matched to a job by its title and company.
"""

import re

_TAG_RE = re.compile(r"^you[’']d be a top applicant$", re.IGNORECASE)
# Lines before the tag that can hold the card's title and company: title, company, location
# and one social-proof line ("2 connections work here"), plus one spare. A wider window
# would reach into the card above.
_CARD_LINES = 5


def _norm(text: str) -> str:
    return " ".join(text.split()).casefold()


def card_key(position: str, company: str) -> tuple[str, str]:
    return _norm(position), _norm(company)


def parse_top_applicant_cards(page_text: str) -> set[tuple[str, str]]:
    """Keys of the tagged cards: every adjacent line pair above a tag is a (title, company)
    candidate, and only a pair equal to a real job's title and company ever matches."""
    lines = [line.strip() for line in page_text.splitlines() if line.strip()]
    keys: set[tuple[str, str]] = set()
    for i, line in enumerate(lines):
        if _TAG_RE.match(line):
            card = lines[max(0, i - _CARD_LINES) : i]
            keys.update(card_key(title, company) for title, company in zip(card, card[1:]))
    return keys
