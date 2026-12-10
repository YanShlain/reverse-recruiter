"""The "Top applicant" tag through search and pipeline."""

from backend.domain.gateways import SearchHits
from backend.infrastructure.linkedin_mcp.gateway import MockLinkedInGateway

ANY = {"keywords": "engineer", "min_match_score": None, "max_days_old": None, "work_type": []}


def _tags(client) -> dict[str, bool | None]:
    resp = client.post("/api/v1/search/", json=ANY)
    assert resp.status_code == 200
    return {r["job_id"]: r["top_applicant"] for r in resp.json()}


def _search_returning(monkeypatch, cards) -> None:
    async def search_jobs(self, filters):
        return SearchHits(self._JOB_IDS, cards)

    monkeypatch.setattr(MockLinkedInGateway, "search_jobs", search_jobs)


def test_search_and_pipeline_carry_the_tag(client):
    tags = _tags(client)
    assert {i for i, tagged in tags.items() if tagged} == {"1001", "1004"}
    assert tags["1002"] is False
    assert client.get("/api/v1/pipeline/1001").json()["top_applicant"] is True


def test_a_later_search_without_the_tag_clears_it(client, monkeypatch):
    _tags(client)
    _search_returning(monkeypatch, set())
    assert _tags(client)["1001"] is False
    assert client.get("/api/v1/pipeline/1001").json()["top_applicant"] is False


def test_unread_page_text_keeps_the_stored_tag(client, monkeypatch):
    _tags(client)
    _search_returning(monkeypatch, None)
    assert _tags(client)["1001"] is True
