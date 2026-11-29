import re

from backend.domain.entities import Job, ProfileSnapshot
from backend.domain.gateways import IMatchScorer


def _tokenize(text: str) -> set[str]:
    return {t.lower() for t in re.findall(r"[a-zA-Z0-9+#]+", text) if len(t) > 2}


def _skill_variants(skill: str) -> list[str]:
    """'Go (Programming Language)' -> ['go (programming language)', 'go'];
    'Model Context Protocol (MCP)' -> [..., 'model context protocol', 'mcp']."""
    low = skill.strip().lower()
    variants = [low]
    m = re.match(r"^(.*?)\s*\(([^)]*)\)$", low)
    if m:
        variants.append(m.group(1))
        inner = m.group(2)
        if " " not in inner:  # an acronym such as LLM or MCP
            variants.append(inner)
    return [v for v in variants if v]


def _mentions(text: str, phrase: str) -> bool:
    """Whole-word match, so multi-word skills like 'distributed systems' count and 'go' skips 'good'."""
    pattern = r"(?<![a-z0-9+#])" + re.escape(phrase) + r"(?![a-z0-9+#])"
    return re.search(pattern, text) is not None


class RulesMatchScorer:
    async def score(self, profile: ProfileSnapshot, job: Job) -> float:
        score = 0.0
        title_tokens = _tokenize(job.position)
        profile_tokens = _tokenize(
            " ".join(profile.experience_titles + [profile.headline])
        )
        skills = {s.strip() for s in profile.skills if s.strip()}
        description = job.description.lower()

        if title_tokens and profile_tokens:
            overlap = len(title_tokens & profile_tokens) / len(title_tokens)
            score += overlap * 40

        if skills and description:
            matched = sum(
                1 for s in skills if any(_mentions(description, v) for v in _skill_variants(s))
            )
            score += matched / len(skills) * 25

        if profile.location and job.location:
            pl, jl = profile.location.lower(), job.location.lower()
            if pl in jl or jl in pl or "remote" in jl:
                score += 15

        if profile.preferred_work_types and job.work_type:
            jw = job.work_type.lower()
            if any(p.lower() in jw for p in profile.preferred_work_types):
                score += 10

        if job.easy_apply:
            score += 5

        return min(round(score, 1), 100.0)
