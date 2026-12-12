"""Stopping a streamed search: the client closes the connection and the backend stops fetching.

The in-process TestClient cannot drop a connection halfway through a response, so this
runs the app on a real uvicorn server, the way the UI talks to it.
"""

import asyncio
import json
import socket
import threading
import time

import httpx
import pytest
import uvicorn

from backend.api.dependencies import get_gateway
from backend.domain.gateways import SearchHits

JOB_IDS = [str(9000 + i) for i in range(40)]
FETCH_SECONDS = 0.15


class SlowJobs:
    """Wraps the mock gateway: 40 job ids, each detail fetch a slow 'page load'."""

    def __init__(self, gateway) -> None:
        self._details = gateway.get_job_details
        self.fetched: list[str] = []
        self.cancelled = False

    async def search_jobs(self, filters: dict) -> list[str]:
        return SearchHits(JOB_IDS)

    async def get_job_details(self, job_id: str):
        try:
            await asyncio.sleep(FETCH_SECONDS)
        except asyncio.CancelledError:
            self.cancelled = True
            raise
        self.fetched.append(job_id)
        job = await self._details(job_id)
        return job.model_copy(update={"job_id": job_id, "position": f"Role {job_id}"})


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture
def server(monkeypatch):
    gateway = get_gateway()
    slow = SlowJobs(gateway)
    monkeypatch.setattr(gateway, "search_jobs", slow.search_jobs)
    monkeypatch.setattr(gateway, "get_job_details", slow.get_job_details)

    from backend.main import app

    port = _free_port()
    srv = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=srv.run, daemon=True)
    thread.start()
    deadline = time.monotonic() + 10
    while not srv.started:
        assert time.monotonic() < deadline, "server did not start"
        time.sleep(0.05)
    yield f"http://127.0.0.1:{port}/api/v1", slow
    srv.should_exit = True
    thread.join(timeout=10)


def test_closing_the_stream_stops_fetching_jobs(server):
    base, slow = server
    body = {"keywords": "engineer", "max_days_old": None, "min_match_score": None, "work_type": []}
    with httpx.Client(timeout=30) as client:
        with client.stream(
            "POST", f"{base}/search/", json=body, headers={"Accept": "application/x-ndjson"}
        ) as resp:
            assert resp.status_code == 200
            events = []
            for line in resp.iter_lines():
                if line:
                    events.append(json.loads(line))
                if events and events[-1]["type"] == "chunk":
                    break  # the user presses Stop after the first chunk
    assert events[0] == {"type": "start", "total": 40}
    assert events[-1]["processed"] == 5

    time.sleep(1.0)  # without the stop, about 6 more jobs would be fetched in this time
    fetched = len(slow.fetched)
    time.sleep(0.5)
    assert len(slow.fetched) == fetched, "jobs are still being fetched after the stop"
    assert fetched <= 7, fetched
    assert slow.cancelled, "the page load in progress was not abandoned"


def test_jobs_fetched_before_the_stop_stay_stored(server):
    base, slow = server
    body = {"keywords": "engineer", "max_days_old": None, "min_match_score": None, "work_type": []}
    with httpx.Client(timeout=30) as client:
        with client.stream(
            "POST", f"{base}/search/", json=body, headers={"Accept": "application/x-ndjson"}
        ) as resp:
            for line in resp.iter_lines():
                if line and json.loads(line)["type"] == "chunk":
                    break
        time.sleep(0.5)
        status = {i: client.get(f"{base}/pipeline/{i}").status_code for i in JOB_IDS}
    assert all(status[i] == 200 for i in JOB_IDS[:5]), status
    assert status[JOB_IDS[-1]] == 404, "a job after the stop was fetched and stored"
