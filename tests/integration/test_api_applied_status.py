"""Lifecycle status "applied": CV sent to the position, set by hand from the details panel."""


def test_a_search_result_can_be_marked_applied(client, search_job_ids):
    job_id = search_job_ids[0]  # never through Apply: applied directly on LinkedIn
    resp = client.patch(f"/api/v1/pipeline/{job_id}", json={"lifecycle_status": "applied"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["lifecycle_status"] == "applied"
    assert body["submitted_at"] is not None  # when the CV went out

    stored = client.get(f"/api/v1/pipeline/{job_id}").json()
    assert stored["lifecycle_status"] == "applied"


def test_marking_applied_again_keeps_the_first_date(client, search_job_ids):
    job_id = search_job_ids[0]
    first = client.patch(f"/api/v1/pipeline/{job_id}", json={"lifecycle_status": "applied"}).json()
    again = client.patch(f"/api/v1/pipeline/{job_id}", json={"lifecycle_status": "applied"}).json()
    assert again["submitted_at"] == first["submitted_at"]


def test_applied_jobs_have_their_own_pipeline_list(client, search_job_ids):
    applied, other = search_job_ids[:2]
    client.patch(f"/api/v1/pipeline/{applied}", json={"lifecycle_status": "applied"})
    client.post("/api/v1/apply", json={"job_ids": [other]})

    listed = client.get("/api/v1/pipeline", params={"lifecycle": "applied"}).json()
    assert [j["job_id"] for j in listed] == [applied]
    in_progress = client.get("/api/v1/pipeline", params={"lifecycle": "in_progress"}).json()
    assert applied not in {j["job_id"] for j in in_progress}


def test_apply_never_reopens_an_applied_job(client, search_job_ids):
    job_id = search_job_ids[0]
    client.patch(f"/api/v1/pipeline/{job_id}", json={"lifecycle_status": "applied"})
    resp = client.post("/api/v1/apply", json={"job_ids": [job_id]})
    assert resp.status_code == 200
    assert resp.json()["jobs"][0]["dimmed"] is True
    assert client.get(f"/api/v1/pipeline/{job_id}").json()["lifecycle_status"] == "applied"


def test_an_applied_job_is_dimmed_in_later_searches(client, search_job_ids):
    job_id = search_job_ids[0]
    client.patch(f"/api/v1/pipeline/{job_id}", json={"lifecycle_status": "applied"})
    rows = client.post("/api/v1/search/", json={"keywords": "engineer"}).json()
    row = next(r for r in rows if r["job_id"] == job_id)
    assert row["lifecycle_status"] == "applied"
    assert row["dimmed"] is True


def test_an_unknown_status_is_rejected_not_a_server_error(client, search_job_ids):
    resp = client.patch(f"/api/v1/pipeline/{search_job_ids[0]}", json={"lifecycle_status": "sent"})
    assert resp.status_code == 422
    resp = client.patch(f"/api/v1/pipeline/{search_job_ids[0]}", json={"progress_stage": "done"})
    assert resp.status_code == 422


def test_old_submitted_names_still_work_and_mean_applied(client, search_job_ids):
    job_id = search_job_ids[0]
    client.post("/api/v1/apply", json={"job_ids": [job_id]})
    confirmed = client.post(
        "/api/v1/pipeline/confirm", json={"job_ids": [job_id], "action": "submitted"}
    ).json()
    assert confirmed[0]["lifecycle_status"] == "applied"
    patched = client.patch(
        f"/api/v1/pipeline/{search_job_ids[1]}", json={"lifecycle_status": "submitted"}
    ).json()
    assert patched["lifecycle_status"] == "applied"
    listed = client.get("/api/v1/pipeline", params={"lifecycle": "submitted"}).json()
    assert {j["job_id"] for j in listed} == {job_id, search_job_ids[1]}


def test_applied_tab_can_include_rejected_jobs(client, search_job_ids):
    applied, rejected = search_job_ids[:2]
    client.patch(f"/api/v1/pipeline/{applied}", json={"lifecycle_status": "applied"})
    client.patch(f"/api/v1/pipeline/{rejected}", json={"rejected": True})
    plain = client.get("/api/v1/pipeline", params={"lifecycle": "applied"}).json()
    assert [j["job_id"] for j in plain] == [applied]
    both = client.get(
        "/api/v1/pipeline", params={"lifecycle": "applied", "include_rejected": "true"}
    ).json()
    assert {j["job_id"] for j in both} == {applied, rejected}
