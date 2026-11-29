import os
import re
from typing import Any

from reverse_recruiter.domain.entities import Job, ProfileSnapshot
from reverse_recruiter.infrastructure.linkedin_mcp.client import McpClientError, McpHttpClient


def _profile_from_raw(raw: dict[str, Any]) -> ProfileSnapshot:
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


_WORK_TYPES = {"remote": "Remote", "hybrid": "Hybrid", "on-site": "On-site", "onsite": "On-site"}
_SALARY_RE = re.compile(r"[$€£₪]\s?\d|\d[\d,.]*\s?[kK]?\s?/\s?(yr|year|mo|month|hr|hour)\b")


def _parse_job_posting_text(text: str) -> dict[str, Any]:
    """Parse the innerText of a LinkedIn job page (mcp-server-linkedin >= 4.23).

    Newer server versions return ``sections.job_posting`` as page text instead of
    structured fields. The page starts with: company, title, then a
    "location · posted · applicants" line, followed by chips such as
    Hybrid / Full-time / Easy Apply, and the description after "About the job".
    """
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    out: dict[str, Any] = {}
    if len(lines) >= 2:
        out["company"], out["title"] = lines[0], lines[1]
    meta_idx = next((i for i, ln in enumerate(lines[:6]) if "·" in ln), None)
    if meta_idx is not None:
        parts = [p.strip() for p in lines[meta_idx].split("·")]
        out["location"] = parts[0]
        for p in parts[1:]:
            low = p.lower()
            if "applicant" in low or "clicked apply" in low:
                out["applicant_count"] = p
            elif "ago" in low or low.startswith(("posted", "reposted")):
                out["posted"] = p
    head_end = next((i for i, ln in enumerate(lines) if ln.lower() == "about the job"), len(lines))
    head = lines[:head_end]
    for ln in head:
        wt = _WORK_TYPES.get(ln.lower())
        if wt and "work_type" not in out:
            out["work_type"] = wt
        if "salary" not in out and _SALARY_RE.search(ln) and len(ln) < 80:
            out["salary"] = ln
    lowered_head = [ln.lower() for ln in head]
    out["easy_apply"] = "easy apply" in lowered_head
    if any(re.match(r"^applied( \d| on |$)", ln) for ln in lowered_head[2:]):
        out["already_applied"] = True
    if head_end < len(lines):
        out["description"] = "\n".join(lines[head_end + 1 :])
    return out


def _job_from_raw(job_id: str, raw: dict[str, Any]) -> Job:
    sections = raw.get("sections")
    if isinstance(sections, dict) and isinstance(sections.get("job_posting"), str):
        raw = {**_parse_job_posting_text(sections["job_posting"]), **{k: v for k, v in raw.items() if k != "sections"}}
    salary = raw.get("salary") or raw.get("salary_range")
    applicants = raw.get("applicant_count") or raw.get("applicants")
    return Job(
        job_id=job_id,
        company=str(raw.get("company") or raw.get("company_name") or ""),
        position=str(raw.get("title") or raw.get("position") or ""),
        published=str(raw.get("posted") or raw.get("published") or raw.get("date_posted") or ""),
        applicant_count=str(applicants) if applicants is not None else None,
        location=str(raw.get("location") or ""),
        work_type=str(raw.get("work_type") or raw.get("workplace_type") or ""),
        salary=str(salary) if salary else None,
        url=str(raw.get("url") or raw.get("job_url") or f"https://www.linkedin.com/jobs/view/{job_id}"),
        description=str(raw.get("description") or ""),
        easy_apply=bool(raw.get("easy_apply")),
        already_applied=raw.get("already_applied") if "already_applied" in raw else None,
    )


_BOT_CHECK_MARKERS = (
    "security verification",
    "verifies you are not a bot",
    "verify you are human",
)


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


class McpLinkedInGateway:
    def __init__(self, base_url: str | None = None, client: McpHttpClient | None = None) -> None:
        url = base_url or os.getenv("MCP_BASE_URL", "http://linkedin-mcp:3000/mcp")
        self._client = client or McpHttpClient(url)

    async def ensure_session(self) -> None:
        try:
            await self._client.call_tool("get_my_profile", {})
        except McpClientError as e:
            msg = e.message.lower()
            # LinkedIn answers a rejected login with an endless redirect loop.
            if "session" in msg or "auth" in msg or "too_many_redirects" in msg:
                raise McpClientError("LinkedIn session expired; re-authenticate via MCP", code="session_expired") from e
            raise

    async def get_my_profile(self) -> ProfileSnapshot:
        raw = await self._client.call_tool("get_my_profile", {"sections": "experience,skills"})
        if isinstance(raw, dict):
            return _profile_from_raw(raw)
        return ProfileSnapshot()

    async def search_jobs(self, filters: dict) -> list[str]:
        args = {k: v for k, v in filters.items() if v is not None and k != "use_llm"}
        args.setdefault("max_pages", 1)
        result = await self._client.call_tool("search_jobs", args)
        if isinstance(result, dict) and not (result.get("job_ids") or result.get("jobs")):
            if _looks_like_bot_check(result):
                raise McpClientError(
                    "LinkedIn showed a bot-verification page instead of search results",
                    code="linkedin_blocked",
                )
            errors = result.get("section_errors")
            if errors:
                # mcp-server-linkedin reports page failures (e.g. navigation
                # timeouts) here while still returning an empty, non-error result.
                raise McpClientError(
                    f"LinkedIn search page failed to load: {_first_error_line(errors)}",
                    code="linkedin_page_error",
                )
        if isinstance(result, dict):
            ids = result.get("job_ids") or result.get("jobs") or []
            if ids and isinstance(ids[0], dict):
                return [str(j.get("job_id") or j.get("id")) for j in ids]
            return [str(i) for i in ids]
        if isinstance(result, list):
            return [str(x) if not isinstance(x, dict) else str(x.get("job_id", x.get("id", ""))) for x in result]
        return []

    async def get_job_details(self, job_id: str) -> Job:
        raw = await self._client.call_tool("get_job_details", {"job_id": job_id})
        if isinstance(raw, dict):
            return _job_from_raw(job_id, raw)
        return Job(job_id=job_id)

    async def ping(self) -> bool:
        return await self._client.ping()


class MockLinkedInGateway:
    """Development gateway when MCP is unavailable."""

    _JOB_IDS = ["1001", "1002", "1003", "1004", "1005"]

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
        return self._JOB_IDS

    async def get_job_details(self, job_id: str) -> Job:
        keywords = "engineer"
        idx = self._JOB_IDS.index(job_id) if job_id in self._JOB_IDS else 0
        companies = ["Acme Corp", "TechStart", "BigCo", "StartupXYZ", "CloudNine"]
        return Job(
            job_id=job_id,
            company=companies[idx % len(companies)],
            position=f"{keywords.title()} — Role {job_id}",
            published="2 days ago",
            applicant_count="47 applicants",
            location="Remote",
            work_type="Remote",
            salary="$120,000 - $160,000" if idx % 2 == 0 else None,
            url=f"https://www.linkedin.com/jobs/view/{job_id}",
            description=f"Looking for a {keywords} with Python and API experience.",
            easy_apply=idx % 3 == 0,
        )

    async def ping(self) -> bool:
        return True
