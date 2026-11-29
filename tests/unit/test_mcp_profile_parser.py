from backend.infrastructure.linkedin_mcp.gateway import _profile_from_raw

MAIN_PROFILE = """Jane Doe

Backend Team Lead @Acme

Berlin, Germany

·

Contact info

Acme

500+ connections

Open to
Add section

Open to work · Recruiters only

Berlin, Germany | On-site · Hybrid

Show details

About

Engineer with 10 years of experience."""

EXPERIENCE = """Experience

Backend Team Lead

Acme · Full-time

Sep 2024 - Present · 2 yrs 3 mos

Berlin, Germany · On-site

* Led a team of 4 engineers.

 Distributed Systems and +5 skills

Senior Software Engineer

Globex

Aug 2018 - Mar 2021 · 2 yrs 8 mos

Built payment services.

Developer

Initech

2005 – 2011

Wrote C# services."""

SKILLS = """Skills

All
Industry Knowledge
Tools & Technologies

Python

Backend Team Lead at Acme

Distributed Systems

3 experiences at Acme and 2 other companies

Go (Programming Language)

Backend Team Lead at Acme

Who your viewers also viewed

Private to you

John Smith

· 2nd

Connect"""


def _raw() -> dict:
    return {
        "url": "https://www.linkedin.com/in/me/",
        "sections": {"main_profile": MAIN_PROFILE, "experience": EXPERIENCE, "skills": SKILLS},
    }


def test_profile_sections_parse_top_card():
    profile = _profile_from_raw(_raw())
    assert profile.headline == "Backend Team Lead @Acme"
    assert profile.location == "Berlin, Germany"
    assert profile.preferred_work_types == ["on-site", "hybrid"]


def test_profile_sections_parse_experience_titles():
    profile = _profile_from_raw(_raw())
    assert profile.experience_titles == ["Backend Team Lead", "Senior Software Engineer", "Developer"]


def test_profile_sections_parse_skills():
    profile = _profile_from_raw(_raw())
    assert profile.skills == ["Python", "Distributed Systems", "Go (Programming Language)"]


def test_profile_sections_keep_raw_and_tolerate_missing_sections():
    profile = _profile_from_raw({"sections": {}})
    assert profile.headline == ""
    assert profile.skills == []
    assert profile.raw == {"sections": {}}
