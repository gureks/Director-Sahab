from unittest.mock import AsyncMock, patch

import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_seed_ingest_fanout_and_outlier_analysis(
    client: AsyncClient,
    auth_headers: dict[str, str],
) -> None:
    creators_resp = await client.get("/api/v1/creators", headers=auth_headers)
    assert creators_resp.status_code == 200
    creator_ids = [c["id"] for c in creators_resp.json()[:2]]
    assert len(creator_ids) == 2

    mock_delta = {
        "title": "Blackwell Ultra Benchmark",
        "key_facts": ["2.5x FP4 throughput", "Open weights released"],
        "delta_48h_metric": "Released 18h ago on GitHub",
        "fact_check_verdict": "verified",
        "verification_notes": "Confirmed via primary benchmark",
    }

    with (
        patch("app.services.ingestion.extract_source_text", new=AsyncMock(return_value="Sample extracted text")),
        patch("app.services.ingestion.run_delta_proof_fact_check", new=AsyncMock(return_value=mock_delta)) as delta_mock,
    ):
        ingest_resp = await client.post(
            "/api/v1/seeds/ingest",
            headers=auth_headers,
            json={
                "source_type": "direct_remix",
                "url": "https://example.com/blackwell",
                "creator_ids": creator_ids,
            },
        )
        assert ingest_resp.status_code == 201
        data = ingest_resp.json()
        assert data["topic_seed"]["title"] == "Blackwell Ultra Benchmark"
        assert len(data["jobs"]) == 2
        assert delta_mock.await_count == 1  # Shared upstream execution ran ONCE

    # Test 20-upload Creator Outlier Analyzer
    fake_entries = [
        {"id": f"v{i}", "title": f"Video {i}", "view_count": 10000 if i < 18 else 45000, "duration": 45}
        for i in range(20)
    ]
    with patch("app.services.outliers._fetch_channel_entries_sync", return_value=("@testchannel", fake_entries)):
        out_resp = await client.post(
            "/api/v1/outliers/analyze",
            headers=auth_headers,
            json={"creator_profile_url": "https://youtube.com/@testchannel", "sample_size": 20},
        )
        assert out_resp.status_code == 201
        out = out_resp.json()
        assert out["sample_size"] == 20
        assert out["median_views"] == 10000
        assert out["threshold_views"] == 30000
        assert out["shortlisted_count"] == 2
        assert out["dropped_count"] == 18
        assert out["videos"][-1]["drop_reason"] is not None
        assert len(out["processing_steps"]) >= 3

    # Test Instagram informative error
    ig_resp = await client.post(
        "/api/v1/outliers/analyze",
        headers=auth_headers,
        json={"creator_profile_url": "https://www.instagram.com/gurek.work/", "sample_size": 20},
    )
    assert ig_resp.status_code == 400
    assert "Instagram profile scraping" in ig_resp.json()["detail"]

    # Test GET /api/v1/seeds/jobs/{job_id}
    job_id = data["jobs"][0]["id"]
    detail_resp = await client.get(f"/api/v1/seeds/jobs/{job_id}", headers=auth_headers)
    assert detail_resp.status_code == 200
    assert detail_resp.json()["job"]["id"] == job_id
    assert detail_resp.json()["topic_seed"]["title"] == "Blackwell Ultra Benchmark"

    # Test PATCH /api/v1/seeds/jobs/{job_id} (edit job details)
    patch_resp = await client.patch(
        f"/api/v1/seeds/jobs/{job_id}",
        headers=auth_headers,
        json={"topic_title": "Blackwell Ultra Edited", "speech_rate_override": 1.25},
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["topic_title"] == "Blackwell Ultra Edited"
    assert patch_resp.json()["speech_rate_override"] == 1.25

    # Test POST /api/v1/seeds/jobs/{job_id}/approve-hook
    approve_resp = await client.post(
        f"/api/v1/seeds/jobs/{job_id}/approve-hook",
        headers=auth_headers,
        json={"hook_index": 2},
    )
    assert approve_resp.status_code == 200
    assert approve_resp.json()["selected_hook_index"] == 2
    assert approve_resp.json()["stage"] == "STORYBOARD_VISUALS"

    # Test DELETE /api/v1/outliers/{analysis_id}
    del_out = await client.delete(f"/api/v1/outliers/{out['id']}", headers=auth_headers)
    assert del_out.status_code == 204

    # Test DELETE /api/v1/seeds/jobs/{job_id}
    del_job = await client.delete(f"/api/v1/seeds/jobs/{job_id}", headers=auth_headers)
    assert del_job.status_code == 204
