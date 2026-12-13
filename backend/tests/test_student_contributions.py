from __future__ import annotations

import base64
import json

import httpx
from fastapi.testclient import TestClient

from app.api.contributions_router import get_contributions_service
from app.main import app
from app.services.recommendation_llm import DeepSeekContributionReviewer
from app.services.student_contributions import StudentContributionsService


def _make_service(tmp_path, mock_response_json: dict | None = None):
    if mock_response_json is not None:
        client = httpx.AsyncClient(
            transport=httpx.MockTransport(
                lambda req: httpx.Response(
                    200,
                    json={"choices": [{"message": {"content": json.dumps(mock_response_json)}}]},
                )
            )
        )
        reviewer = DeepSeekContributionReviewer(api_key="test-key", client=client)
    else:
        reviewer = DeepSeekContributionReviewer(api_key=None)
    return StudentContributionsService(
        storage_path=tmp_path / "student_contributions.json",
        uploads_dir=tmp_path / "uploads",
        reviewer=reviewer,
        room_profiles={
            "R012": {
                "building_id": "B03",
                "room_type": "laboratory",
                "installed_power_kw": 12.5,
                "equipment_counts": {"num_ac": 2, "num_computers": 30},
            }
        },
    )


def test_seeded_four_vtu_usn_profiles_exist(tmp_path):
    svc = _make_service(tmp_path)
    app.dependency_overrides[get_contributions_service] = lambda: svc
    try:
        with TestClient(app) as client:
            res = client.get("/api/contributions")
        assert res.status_code == 200
        body = res.json()
        usns = {s["usn"]: s for s in body["students"]}
        assert set(usns) == {"1CR25CS105", "1CR25CS166", "1CR25CS162", "1CR25CS156"}
        assert usns["1CR25CS105"]["total_points"] == 82
        assert usns["1CR25CS105"]["shortfall_points"] == 18
        assert usns["1CR25CS105"]["approved_unclaimed_points"] == 8
        assert usns["1CR25CS156"]["total_points"] == 96
        assert usns["1CR25CS156"]["shortfall_points"] == 4
        assert body["college_recommendation_list"]
    finally:
        app.dependency_overrides.pop(get_contributions_service, None)


def test_submit_blog_with_attachment_deepseek_approve_claim_and_coordinator_approve(tmp_path):
    svc = _make_service(
        tmp_path,
        {
            "approved": True,
            "suggested_points": 8,
            "impact_summary": "Turned off 15 lab PCs and 2 AC units in R012 after evening lab.",
            "review_feedback": "Verified attachment log and room energy details; approved for +8 VTU points.",
            "recommendation_reason": "Add to College Recommendation List for post-lab HVAC and PC shutdown.",
        },
    )
    app.dependency_overrides[get_contributions_service] = lambda: svc
    sample_log = base64.b64encode(b"R012 shutdown checklist: 15 PCs off at 17:10 IST").decode("ascii")
    try:
        with TestClient(app) as client:
            submit = client.post(
                "/api/contributions",
                json={
                    "usn": "1CR25CS166",
                    "room_id": "R012",
                    "method_category": "Lab PC Batch Shutdown",
                    "title": "Evening R012 PC & AC Power-Off Check",
                    "blog_text": (
                        "Checked laboratory R012 at 17:10 IST after final batch left and switched off "
                        "15 idle workstations, lights, and both split AC units cleanly."
                    ),
                    "estimated_kwh_saved": 4.2,
                    "attachments": [
                        {
                            "filename": "r012_checklist.txt",
                            "content_type": "text/plain",
                            "data_base64": sample_log,
                        }
                    ],
                },
            )
            assert submit.status_code == 200
            sub_body = submit.json()
            contrib = sub_body["contribution"]
            assert contrib["ai_status"] == "approved"
            assert contrib["suggested_points"] == 8
            assert contrib["in_college_recommendation_list"] is True
            assert len(contrib["attachments"]) == 1

            att_res = client.get(contrib["attachments"][0]["url"])
            assert att_res.status_code == 200
            assert b"R012 shutdown checklist" in att_res.content
            assert att_res.headers.get("x-content-type-options") == "nosniff"

            claim = client.post(
                f"/api/contributions/{contrib['contribution_id']}/claim",
                json={"usn": "1CR25CS166"},
            )
            assert claim.status_code == 200
            assert claim.json()["student"]["total_points"] == 98
            assert claim.json()["student"]["shortfall_points"] == 2

            approve = client.post(f"/api/contributions/{contrib['contribution_id']}/approve")
            assert approve.status_code == 200
            assert approve.json()["contribution"]["claim_status"] == "college_approved"
    finally:
        app.dependency_overrides.pop(get_contributions_service, None)


def test_claim_pushes_shortfall_student_to_100_and_blocks_excess_claims(tmp_path):
    svc = _make_service(tmp_path)
    app.dependency_overrides[get_contributions_service] = lambda: svc
    try:
        with TestClient(app) as client:
            # Seeded 1CR25CS156 starts at 96/100 with +6 unclaimed approved points.
            claim = client.post(
                "/api/contributions/contrib-seed-156a/claim",
                json={"usn": "1CR25CS156"},
            )
            assert claim.status_code == 200
            assert claim.json()["student"]["total_points"] == 102
            assert claim.json()["student"]["shortfall_points"] == 0
            assert claim.json()["student"]["graduation_ready"] is True

            # Submitting another approved entry and trying to claim after 100/100 is rejected cleanly.
            sub = client.post(
                "/api/contributions",
                json={
                    "usn": "1CR25CS156",
                    "room_id": "R012",
                    "method_category": "Idle AC & Lights Shutoff",
                    "title": "Extra classroom AC shutoff verification",
                    "blog_text": (
                        "Switched off idle lights, ceiling fans, and AC unit after afternoon lecture "
                        "in B03 laboratory and saved electricity across three hours."
                    ),
                },
            )
            assert sub.status_code == 200
            extra_id = sub.json()["contribution"]["contribution_id"]
            second_claim = client.post(
                f"/api/contributions/{extra_id}/claim",
                json={"usn": "1CR25CS156"},
            )
            assert second_claim.status_code == 409
    finally:
        app.dependency_overrides.pop(get_contributions_service, None)


def test_rejects_unsupported_attachment_extension(tmp_path):
    svc = _make_service(tmp_path)
    app.dependency_overrides[get_contributions_service] = lambda: svc
    try:
        with TestClient(app) as client:
            res = client.post(
                "/api/contributions",
                json={
                    "usn": "1CR25CS105",
                    "room_id": "R012",
                    "method_category": "Idle AC & Lights Shutoff",
                    "title": "Unsafe attachment rejection check",
                    "blog_text": "Turned off idle ACs and lights across classroom to save electricity today.",
                    "attachments": [
                        {
                            "filename": "payload.html",
                            "content_type": "text/html",
                            "data_base64": base64.b64encode(b"<script>alert(1)</script>").decode("ascii"),
                        }
                    ],
                },
            )
        assert res.status_code == 422
    finally:
        app.dependency_overrides.pop(get_contributions_service, None)


def test_contributions_overview_includes_fast_rooms_and_fallback(tmp_path):
    svc = _make_service(tmp_path)
    app.dependency_overrides[get_contributions_service] = lambda: svc
    try:
        with TestClient(app) as client:
            res = client.get("/api/contributions")
        assert res.status_code == 200
        rooms = res.json()["rooms"]
        assert len(rooms) >= 1
        assert rooms[0]["room_id"] == "R012"
        assert rooms[0]["building_id"] == "B03"
    finally:
        app.dependency_overrides.pop(get_contributions_service, None)

    fallback_svc = StudentContributionsService(
        storage_path=tmp_path / "fallback.json",
        uploads_dir=tmp_path / "fallback_uploads",
        reviewer=DeepSeekContributionReviewer(api_key=None),
        room_profiles={},
    )
    app.dependency_overrides[get_contributions_service] = lambda: fallback_svc
    try:
        with TestClient(app) as client:
            res = client.get("/api/contributions")
        assert res.status_code == 200
        assert len(res.json()["rooms"]) == 50
    finally:
        app.dependency_overrides.pop(get_contributions_service, None)


def test_student_portal_login_requires_cmrit_password(tmp_path):
    svc = _make_service(tmp_path)
    app.dependency_overrides[get_contributions_service] = lambda: svc
    try:
        with TestClient(app) as client:
            ok = client.post(
                "/api/contributions/login",
                json={"usn": "1cr25cs105", "password": "cmrit@123"},
            )
            assert ok.status_code == 200
            assert ok.json()["student"]["usn"] == "1CR25CS105"

            bad_pw = client.post(
                "/api/contributions/login",
                json={"usn": "1CR25CS105", "password": "wrong-password"},
            )
            assert bad_pw.status_code == 401

            bad_usn = client.post(
                "/api/contributions/login",
                json={"usn": "1CR25CS999", "password": "cmrit@123"},
            )
            assert bad_usn.status_code == 401
    finally:
        app.dependency_overrides.pop(get_contributions_service, None)
