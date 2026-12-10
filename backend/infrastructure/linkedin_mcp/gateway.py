import logging
import os
import re
import time
from collections.abc import Callable
from typing import Any

from backend.domain.entities import Job, ProfileSnapshot
from backend.domain.gateways import SearchHits
from backend.domain.top_applicant import card_key, parse_top_applicant_cards
from backend.infrastructure.linkedin_mcp.client import McpClientError, McpHttpClient

logger = logging.getLogger(__name__)

_UI_LINE_PREFIXES = (
    "Apply",
    "Save",
    "Share",
    "Use AI",
    "Show match",
    "Tailor my",
    "Help me",
    "Retry Premium",
    "Promoted",
    "Viewed",
    "Be an early",
    "Responses managed",
    "Set alert",
    "Jump to",
    "Are these results",
    "Your feedback",
)
_WORKPLACE_TYPES = ("Remote", "Hybrid", "On-site", "Onsite")


def _meaningful_lines(text: str) -> list[str]:
    lines: list[str] = []
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        if any(stripped.startswith(prefix) for prefix in _UI_LINE_PREFIXES):
            continue
        lines.append(stripped)
    return lines


def _parse_job_posting_section(text: str) -> dict[str, Any]:
    """Parse linkedin-scraper MCP job_posting section text into job fields."""
    lines = _meaningful_lines(text)
    if not lines:
        return {}

    company = lines[0]
    position = ""
    location = ""
    published = ""
    applicant_count: str | None = None
    work_parts: list[str] = []
    easy_apply = "easy apply" in text.lower()

    idx = 1
    if idx < len(lines) and "·" not in lines[idx] and lines[idx] not in _WORKPLACE_TYPES + ("Full-time", "Part-time", "Contract"):
        position = lines[idx]
        idx += 1

    for line in lines[idx:]:
        if line in _WORKPLACE_TYPES:
            work_parts.append(line)
            continue
        if line in ("Full-time", "Part-time", "Contract", "Internship", "Temporary"):
            work_parts.append(line)
            continue
        if "·" in line:
            parts = [p.strip() for p in line.split("·")]
            if parts and not location:
                location = parts[0]
            for part in parts[1:]:
                lower = part.lower()
                if "ago" in lower or "hour" in lower or "day" in lower or "week" in lower:
                    published = part
                elif "applicant" in lower or "clicked apply" in lower:
                    applicant_count = part
            continue
        if line.startswith("About the job"):
            break

    description = ""
    if "About the job" in text:
        description = text.split("About the job", 1)[-1].strip()
        if description.lower().startswith("\n"):
            description = description.lstrip()

    return {
        "company": company,
        "title": position,
        "location": location,
        "published": published,
        "applicant_count": applicant_count,
        "work_type": ", ".join(work_parts),
        "description": description,
        "easy_apply": easy_apply,
    }


_DATE_RANGE_RE = re.compile(
    r"^(?:(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]* )?\d{4}\s*[-–]"
)
# Lines under each skill that describe where it was used/endorsed, not the skill itself.
_SKILL_CONTEXT_RE = re.compile(
    r" at |\bexperiences?\b|endorse|^Passed |^Show all|^See |^\+?\d+ ", re.IGNORECASE
)
_SKILLS_END_MARKERS = (
    "Who your viewers also viewed",
    "People also viewed",
    "People you may know",
    "You might like",
    "Private to you",
)


def _blocks(text: str) -> list[str]:
    """Split section text on blank lines into stripped, non-empty blocks."""
    return [b.strip() for b in re.split(r"\n\s*\n", text) if b.strip()]


def _parse_main_profile_section(text: str) -> dict[str, Any]:
    """Top card text: name, headline, location, then UI noise and 'Open to work' details."""
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    headline = lines[1] if len(lines) > 1 else ""
    location = lines[2] if len(lines) > 2 and lines[2] != "·" else ""

    work_types: list[str] = []
    for i, line in enumerate(lines):
        if not line.startswith("Open to work"):
            continue
        # Next "<location> | On-site · Hybrid" line holds the preferred workplace types.
        for follow in lines[i + 1 : i + 4]:
            if "|" in follow:
                for part in follow.split("|", 1)[1].split("·"):
                    wt = part.strip()
                    if wt in _WORKPLACE_TYPES:
                        work_types.append("on-site" if wt == "Onsite" else wt.lower())
                break
        break
    return {"headline": headline, "location": location, "preferred_work_types": work_types}


def _parse_experience_section(text: str) -> list[str]:
    """A title is the line two lines above a date range ('Sep 2024 - Present', '2005 – 2011')."""
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    titles: list[str] = []
    for i in range(len(lines) - 2):
        if _DATE_RANGE_RE.match(lines[i + 2]) and not _DATE_RANGE_RE.match(lines[i]):
            titles.append(lines[i])
    return titles


def _parse_skills_section(text: str) -> list[str]:
    """Skills are single-line blocks; the 'Skills' header, filter tabs and context lines are skipped."""
    skills: list[str] = []
    for block in _blocks(text):
        if block.startswith(_SKILLS_END_MARKERS):
            break  # LinkedIn sidebar (people suggestions) appended after the skills list
        if "\n" in block or block == "Skills" or _SKILL_CONTEXT_RE.search(block):
            continue
        if block not in skills:
            skills.append(block)
    return skills


def _profile_from_raw(raw: dict[str, Any]) -> ProfileSnapshot:
    sections = raw.get("sections")
    if isinstance(sections, dict) and not raw.get("headline"):
        return _profile_from_sections(raw, sections)

    skills: list[str] = []
    experience_titles: list[str] = []
    if isinstance(raw.get("skills"), list):
        for s in raw["skills"]:
            if isinstance(s, str):
                skills.append(s)
            elif isinstance(s, dict) and s.get("name"):
                skills.append(str(s["name"]))
    if isinstance(raw.get("experience"), list):
        for exp in raw["experience"]:
            if isinstance(exp, dict) and exp.get("title"):
                experience_titles.append(str(exp["title"]))
    headline = str(raw.get("headline") or raw.get("name") or "")
    location = str(raw.get("location") or "")
    return ProfileSnapshot(
        headline=headline,
        location=location,
        skills=skills,
        experience_titles=experience_titles,
        preferred_work_types=[],
        raw=raw,
    )


def _profile_from_sections(raw: dict[str, Any], sections: dict[str, Any]) -> ProfileSnapshot:
    """Build a profile from linkedin-scraper MCP's per-section page text."""

    def text(key: str) -> str:
        value = sections.get(key)
        return value if isinstance(value, str) else ""

    main = _parse_main_profile_section(text("main_profile"))
    return ProfileSnapshot(
        headline=main["headline"],
        location=main["location"],
        skills=_parse_skills_section(text("skills")),
        experience_titles=_parse_experience_section(text("experience")),
        preferred_work_types=main["preferred_work_types"],
        raw=raw,
    )


def _job_from_raw(job_id: str, raw: dict[str, Any]) -> Job:
    parsed: dict[str, Any] = {}
    sections = raw.get("sections")
    if isinstance(sections, dict):
        posting = sections.get("job_posting")
        if isinstance(posting, str) and posting.strip():
            parsed = _parse_job_posting_section(posting)

    salary = raw.get("salary") or raw.get("salary_range") or parsed.get("salary")
    applicants = (
        raw.get("applicant_count")
        or raw.get("applicants")
        or parsed.get("applicant_count")
    )
    url = str(
        raw.get("url")
        or raw.get("job_url")
        or f"https://www.linkedin.com/jobs/view/{job_id}"
    )
    if "/jobs/view/" not in url:
        url = f"https://www.linkedin.com/jobs/view/{job_id}/"

    return Job(
        job_id=job_id,
        company=str(raw.get("company") or raw.get("company_name") or parsed.get("company") or ""),
        position=str(raw.get("title") or raw.get("position") or parsed.get("title") or ""),
        published=str(
            raw.get("posted")
            or raw.get("published")
            or raw.get("date_posted")
            or parsed.get("published")
            or ""
        ),
        applicant_count=str(applicants) if applicants is not None else None,
        location=str(raw.get("location") or parsed.get("location") or ""),
        work_type=str(
            raw.get("work_type") or raw.get("workplace_type") or parsed.get("work_type") or ""
        ),
        salary=str(salary) if salary else None,
        url=url,
        description=str(raw.get("description") or parsed.get("description") or ""),
        easy_apply=bool(raw.get("easy_apply") or parsed.get("easy_apply")),
        already_applied=raw.get("already_applied") if "already_applied" in raw else None,
    )


_BOT_CHECK_MARKERS = (
    "security verification",
    "verifies you are not a bot",
    "verify you are human",
)


def _session_error(e: McpClientError) -> McpClientError | None:
    msg = e.message.lower()
    # LinkedIn answers a rejected login with an endless redirect loop.
    if "session" in msg or "auth" in msg or "too_many_redirects" in msg:
        return McpClientError(
            "LinkedIn session expired; re-authenticate via MCP",
            code="session_expired",
        )
    return None


def _first_error_line(errors: Any) -> str:
    first = next(iter(errors.values()), errors) if isinstance(errors, dict) else errors
    if isinstance(first, dict):
        first = first.get("message") or first.get("error") or next(iter(first.values()), "")
    text = str(first).strip()
    return text.splitlines()[0][:200] if text else "unknown error"


def _looks_like_bot_check(result: dict[str, Any]) -> bool:
    sections = result.get("sections")
    text = " ".join(str(v) for v in sections.values()) if isinstance(sections, dict) else ""
    lowered = text.lower()
    return any(marker in lowered for marker in _BOT_CHECK_MARKERS)


# mcp-server-linkedin names the filters LinkedIn did not keep by their URL parameter.
_DROPPED_NAMES_RE = re.compile(r"did not keep (.+?) \(landed on")
_FILTER_LABELS = {
    "f_TPR": "date posted",
    "f_JT": "job type",
    "f_E": "experience level",
    "f_EA": "Easy Apply",
    "f_WT": "work type",
    "sortBy": "sort order",
}


def _dropped_filters(result: Any) -> list[str]:
    """Names of the filters reported as `filters_dropped`; empty when all were kept."""
    errors = result.get("section_errors") if isinstance(result, dict) else None
    entry = errors.get("search_results") if isinstance(errors, dict) else None
    if not isinstance(entry, dict) or entry.get("error_type") != "filters_dropped":
        return []
    match = _DROPPED_NAMES_RE.search(str(entry.get("error_message", "")))
    # Unreadable message: assume the location is among them, the filter that matters most.
    return [n.strip() for n in match.group(1).split(",")] if match else ["location"]


def _location_in_keywords(args: dict[str, Any]) -> dict[str, Any]:
    """The redesigned LinkedIn search reads the location from the words of the query."""
    moved = {k: v for k, v in args.items() if k != "location"}
    moved["keywords"] = f"{args['keywords']} in {args['location']}"
    return moved


class McpLinkedInGateway:
    # Loading the profile costs three LinkedIn page loads and it rarely changes.
    PROFILE_TTL_SECONDS = 30 * 60

    def __init__(
        self,
        base_url: str | None = None,
        client: McpHttpClient | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        url = base_url or os.getenv("MCP_BASE_URL", "http://127.0.0.1:3001/mcp")
        self._client = client or McpHttpClient(url)
        self._clock = clock
        self._profile: ProfileSnapshot | None = None
        self._profile_at = 0.0
        # Set once LinkedIn drops the location parameter, so later searches skip that attempt.
        self._drops_location = False

    async def ensure_session(self) -> None:
        await self.get_my_profile()

    async def get_my_profile(self) -> ProfileSnapshot:
        # Cached: a search calls ensure_session() and then get_my_profile(),
        # which used to load the same three profile pages twice.
        if self._profile is not None and self._clock() - self._profile_at < self.PROFILE_TTL_SECONDS:
            return self._profile
        try:
            raw = await self._client.call_tool(
                "get_my_profile", {"sections": "experience,skills"}
            )
        except McpClientError as e:
            raise (_session_error(e) or e) from e
        profile = _profile_from_raw(raw) if isinstance(raw, dict) else ProfileSnapshot()
        if profile.headline or profile.skills or profile.experience_titles:
            self._profile, self._profile_at = profile, self._clock()
        return profile

    async def search_jobs(self, filters: dict) -> list[str]:
        args = {k: v for k, v in filters.items() if v is not None}
        args.setdefault("max_pages", 1)
        location = args.get("location")
        moved = bool(location) and self._drops_location
        result = await self._call_search(_location_in_keywords(args) if moved else args)
        dropped = _dropped_filters(result)
        if location and "location" in dropped:
            self._drops_location = moved = True
            result = await self._call_search(_location_in_keywords(args))
            dropped += _dropped_filters(result)

        warnings: list[str] = []
        if moved:
            warnings.append(
                f'LinkedIn ignored the location filter, so "{location}" was added to the '
                "search keywords instead. Check the Location column."
            )
        # A location nobody asked for cannot be dropped, so it is handled above.
        others = dict.fromkeys(_FILTER_LABELS.get(n, n) for n in dropped if n != "location")
        if others:
            warnings.append(
                f"LinkedIn ignored these filters: {', '.join(others)}. "
                "Results are broader than you asked for."
            )
        for warning in warnings:
            logger.warning(warning)

        ids: list[Any] = []
        cards = None
        if isinstance(result, dict):
            ids = result.get("job_ids") or result.get("jobs") or []
            sections = result.get("sections")
            page_text = sections.get("search_results") if isinstance(sections, dict) else None
            cards = parse_top_applicant_cards(str(page_text)) if page_text else None
        elif isinstance(result, list):
            ids = result
        return SearchHits(
            [str(x.get("job_id") or x.get("id", "")) if isinstance(x, dict) else str(x) for x in ids],
            cards,
            warnings,
        )

    async def _call_search(self, args: dict[str, Any]) -> Any:
        """One `search_jobs` tool call; raises when it failed rather than found nothing."""
        try:
            result = await self._client.call_tool("search_jobs", args)
        except McpClientError as e:
            raise (_session_error(e) or e) from e
        if isinstance(result, dict) and not (result.get("job_ids") or result.get("jobs")):
            if _looks_like_bot_check(result):
                raise McpClientError(
                    "LinkedIn showed a bot-verification page instead of search results",
                    code="linkedin_blocked",
                )
            errors = result.get("section_errors")
            # Dropped filters are not a page failure: the search ran, only broader.
            if errors and not _dropped_filters(result):
                # mcp-server-linkedin reports page failures (e.g. navigation
                # timeouts) here while still returning an empty, non-error result.
                raise McpClientError(
                    f"LinkedIn search page failed to load: {_first_error_line(errors)}",
                    code="linkedin_page_error",
                )
        return result

    async def get_job_details(self, job_id: str) -> Job:
        raw = await self._client.call_tool("get_job_details", {"job_id": job_id})
        if isinstance(raw, dict):
            return _job_from_raw(job_id, raw)
        return Job(job_id=job_id)

    async def ping(self) -> bool:
        return await self._client.ping()


def _mock_insights(growth: str) -> str:
    return (
        "Exclusive Job Seeker Insights about the company\n\n"
        f"Total employees\n\n{growth}\n\nCompany-wide\n\n2 year growth\n"
    )


class MockLinkedInGateway:
    """Development gateway when MCP is unavailable."""

    _JOB_IDS = ["1001", "1002", "1003", "1004", "1005"]

    # Premium insights text per job (1003 has none: the upsell shown to non-Premium accounts).
    # No profile skill words in here, so match scores stay unchanged.
    _UPSELL = (
        "Job search faster with Premium | Access company insights like strategic priorities, "
        "headcount growth and more"
    )

    _INSIGHTS = {
        "1001": (
            "Exclusive Job Seeker Insights about the company\n\n"
            "Hiring & headcount\nThe company grew with 63% employee percentage difference\n\n"
            "Total employees\n\n88%\n\nCompany-wide\n\n2 year growth\n\n"
            "69%\n\nEngineering\n\n2 year growth\n"
        ),
        "1002": _mock_insights("10%"),
        "1004": _mock_insights("−12%"),
        "1005": _mock_insights("30%"),
    }

    async def ensure_session(self) -> None:
        return

    async def get_my_profile(self) -> ProfileSnapshot:
        return ProfileSnapshot(
            headline="Software Engineer",
            location="San Francisco, CA",
            skills=["Python", "FastAPI", "React", "TypeScript"],
            experience_titles=["Senior Software Engineer", "Backend Developer"],
            preferred_work_types=["remote", "hybrid"],
        )

    async def search_jobs(self, filters: dict) -> list[str]:
        # LinkedIn tags 1001 and 1004 as "top applicant" for the mock profile.
        return SearchHits(
            self._JOB_IDS,
            {
                card_key("Engineer — Role 1001", "Acme Corp"),
                card_key("Engineer — Role 1004", "StartupXYZ"),
            },
        )

    async def get_job_details(self, job_id: str) -> Job:
        keywords = "engineer"
        idx = self._JOB_IDS.index(job_id) if job_id in self._JOB_IDS else 0
        companies = ["Acme Corp", "TechStart", "BigCo", "StartupXYZ", "CloudNine"]
        # (published, work_type, location, extra skills in the description): varied so the
        # search filters are observable. With the default filters 1001 and 1003 pass, 1002 scores < 60.
        published, work_type, location, extra = [
            ("5 hours ago", "Hybrid", "San Francisco, CA", " FastAPI, React and TypeScript"),
            ("1 day ago", "On-site", "Austin, TX", ""),
            ("2 days ago", "Hybrid", "San Francisco, CA", " FastAPI, React and TypeScript"),
            ("3 weeks ago", "Remote", "Remote", ""),
            ("2 days ago", "Remote", "Remote", ""),
        ][idx % 5]
        return Job(
            job_id=job_id,
            company=companies[idx % len(companies)],
            position=f"{keywords.title()} — Role {job_id}",
            published=published,
            applicant_count="47 applicants",
            location=location,
            work_type=work_type,
            salary="$120,000 - $160,000" if idx % 2 == 0 else None,
            url=f"https://www.linkedin.com/jobs/view/{job_id}",
            description=(
                f"Looking for a {keywords} with Python and API experience.{extra}"
                f"\n\n{self._INSIGHTS[job_id] if job_id in self._INSIGHTS else self._UPSELL}"
            ),
            easy_apply=idx % 3 == 0,
            company_size=["51-200", "11-50", "10001+", "201-500", "1001-5000"][idx % 5],
            employees_on_linkedin=[73, 24, 7046, 208, 1545][idx % 5],
        )

    async def ping(self) -> bool:
        return True
