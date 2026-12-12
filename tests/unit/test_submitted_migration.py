"""'submitted' was merged into 'applied': saved records are converted on the first read."""

import json

from backend.domain.enums import LifecycleState
from backend.infrastructure.json.job_store import JsonJobStore


async def test_saved_submitted_records_become_applied_in_the_file(tmp_path):
    path = tmp_path / "pipeline_jobs.json"
    path.write_text(
        json.dumps(
            {
                "a": {"job_id": "a", "lifecycle_status": "submitted", "submitted_at": "2026-11-01T10:00:00Z"},
                "b": {"job_id": "b", "lifecycle_status": "skipped"},
                "c": {"job_id": "c", "lifecycle_status": None},
            }
        ),
        encoding="utf-8",
    )
    store = JsonJobStore(tmp_path)

    job = await store.get_by_job_id("a")
    assert job.lifecycle_status == LifecycleState.APPLIED
    assert job.submitted_at is not None  # the date the CV went out is kept

    saved = json.loads(path.read_text(encoding="utf-8"))
    assert saved["a"]["lifecycle_status"] == "applied"
    assert saved["b"]["lifecycle_status"] == "skipped"
    assert saved["c"]["lifecycle_status"] is None


async def test_a_file_without_submitted_is_not_rewritten(tmp_path):
    path = tmp_path / "pipeline_jobs.json"
    path.write_text(json.dumps({"b": {"job_id": "b", "lifecycle_status": "skipped"}}), encoding="utf-8")
    before = path.stat().st_mtime_ns
    await JsonJobStore(tmp_path).get_by_job_id("b")
    assert path.stat().st_mtime_ns == before
