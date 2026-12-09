"""FM-9 (review round 3): an empty refetch keeps the stored company, position and url."""

from backend.domain.entities import Job, PipelineJob
from tests.unit.test_growth_refetch import _NO_FILTERS, _Gateway, _service, _Store


async def test_empty_refetch_keeps_stored_fields() -> None:
    store = _Store()
    await store.upsert_pipeline(
        PipelineJob(
            job_id="1001",
            company="Acme",
            position="Engineer",
            url="https://example.com/1001",
            description="old text",
        )
    )
    gateway = _Gateway(["1001"], {"1001": Job(job_id="1001")})

    jobs = await _service(store, gateway).run_search(dict(_NO_FILTERS))

    assert gateway.fetched == ["1001"]
    stored = await store.get_by_job_id("1001")
    assert stored is not None
    assert (stored.company, stored.position, stored.url) == (
        "Acme",
        "Engineer",
        "https://example.com/1001",
    )
    assert stored.description == "old text"
    assert jobs[0].company == "Acme"
