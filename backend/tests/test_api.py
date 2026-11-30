import io
import os
import sys
from pathlib import Path
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest
from app import create_app
from models import db
from seed import seed_database


@pytest.fixture()
def client(tmp_path):
    app = create_app(
        {
            "TESTING": True,
            "SQLALCHEMY_DATABASE_URI": f"sqlite:///{tmp_path / 'test.db'}",
            "UPLOAD_DIR": tmp_path / "uploads",
            "ADMIN_API_KEY": "test-secret-key",
        }
    )
    with app.app_context():
        db.create_all()
        seed_database()
    with app.test_client() as test_client:
        yield test_client


def test_health(client):
    res = client.get("/api/health")
    assert res.status_code == 200
    assert res.get_json()["status"] == "ok"


def test_list_and_search_candidates(client):
    res = client.get("/api/candidates")
    assert res.status_code == 200
    data = res.get_json()
    assert data["total"] == 10

    # Search by Hindi alias
    res_hi = client.get("/api/candidates?q=अरविंद")
    assert res_hi.status_code == 200
    assert res_hi.get_json()["total"] == 1
    assert res_hi.get_json()["candidates"][0]["full_name"] == "Arvind Kumar Sharma"


def test_candidate_report_card_sections_and_no_invented_parliament_record(client):
    # Candidate 1 (MP) has parliamentary record
    res_mp = client.get("/api/candidates/1")
    assert res_mp.status_code == 200
    cand_mp = res_mp.get_json()["candidate"]
    assert cand_mp["parliamentary_record"] is not None
    assert cand_mp["parliamentary_record"]["questions_asked"] == 142
    assert len(cand_mp["election_records"]) == 2  # historical records preserved
    assert len(cand_mp["sources"]) >= 1

    # Candidate 2 (non-MP) must have parliamentary_record == None
    res_non_mp = client.get("/api/candidates/2")
    assert res_non_mp.status_code == 200
    cand_non_mp = res_non_mp.get_json()["candidate"]
    assert cand_non_mp["parliamentary_record"] is None


def test_neutral_comparison(client):
    res = client.get("/api/compare?a=1&b=2")
    assert res.status_code == 200
    data = res.get_json()
    assert data["candidate_a"]["full_name"] == "Arvind Kumar Sharma"
    assert data["candidate_b"]["full_name"] == "Meera Deshmukh"
    assert "does not rank or endorse" in data["disclaimer"]


def test_scan_poster_image_and_privacy_delete(client):
    buf = io.BytesIO()
    Image.new("RGB", (200, 100), color="white").save(buf, format="PNG")
    buf.seek(0)

    res = client.post(
        "/api/scan",
        data={
            "image": (buf, "poster.png"),
            "manual_text": "Vote for Arvind Kumar Sharma BJP New Delhi Lok Sabha 2024",
            "language": "en",
            "keep_image": "true",
        },
        content_type="multipart/form-data",
    )
    assert res.status_code == 200
    data = res.get_json()
    assert data["requires_confirmation"] is True
    assert data["scan_id"] is not None
    assert len(data["matches"]) >= 1
    assert data["matches"][0]["candidate"]["full_name"] == "Arvind Kumar Sharma"
    assert data["matches"][0]["confidence"] >= 70

    # Delete uploaded image per privacy requirement
    del_res = client.delete(f"/api/scan/{data['scan_id']}")
    assert del_res.status_code == 200
    assert del_res.get_json()["deleted"] is True


def test_admin_auth_create_verify_and_audit_log(client):
    # Unauthorized without key
    res_unauth = client.post("/api/admin/candidates", json={"full_name": "Test", "state": "Delhi"})
    assert res_unauth.status_code == 401

    headers = {"X-Admin-Key": "test-secret-key"}
    res_create = client.post(
        "/api/admin/candidates",
        headers=headers,
        json={
            "full_name": "Asha Verma",
            "state": "Bihar",
            "candidate_type": "Candidate",
            "verification_status": "awaiting_verification",
        },
    )
    assert res_create.status_code == 201
    cand_id = res_create.get_json()["candidate"]["id"]

    res_verify = client.put(
        f"/api/admin/candidates/{cand_id}",
        headers=headers,
        json={"verification_status": "verified_official"},
    )
    assert res_verify.status_code == 200
    assert res_verify.get_json()["candidate"]["verification_status"] == "verified_official"

    res_logs = client.get("/api/admin/audit-logs", headers=headers)
    assert res_logs.status_code == 200
    assert len(res_logs.get_json()["logs"]) >= 2


def test_pagination_filters_and_sub_endpoints(client):
    res = client.get("/api/candidates/search?state=Delhi&election_year=2024&page=1&per_page=5")
    assert res.status_code == 200
    data = res.get_json()
    assert data["page"] == 1
    assert data["total"] >= 1

    el_res = client.get("/api/candidates/1/elections")
    assert el_res.status_code == 200
    assert len(el_res.get_json()["elections"]) == 2

    aff_res = client.get("/api/candidates/1/affidavits")
    assert aff_res.status_code == 200
    assert len(aff_res.get_json()["affidavits"]) == 1

    parl_res = client.get("/api/candidates/1/parliamentary-records")
    assert parl_res.status_code == 200
    assert len(parl_res.get_json()["parliamentary_records"]) == 1


def test_bulk_csv_import_dedup_merge_and_sync_stats(client):
    headers = {"X-Admin-Key": "test-secret-key"}
    csv_payload = (
        "full_name,party,constituency,state,election_type,election_year,education,profession,declared_assets,declared_liabilities\n"
        "Rajeshwari Devi,INC,Patna Sahib,Bihar,Lok Sabha,2024,M.A.,Social Worker,Rs 9500000,Rs 200000\n"
    )
    res_imp = client.post(
        "/api/admin/import",
        headers=headers,
        data={
            "file": (io.BytesIO(csv_payload.encode("utf-8")), "candidates.csv"),
            "source_name": "ECI Open CSV",
            "source_url": "https://www.eci.gov.in/open-data.csv",
            "source_type": "verified_official",
        },
        content_type="multipart/form-data",
    )
    assert res_imp.status_code == 201
    assert res_imp.get_json()["summary"]["created"] == 1

    # Re-importing identical file must skip via SHA-256 hash
    res_imp2 = client.post(
        "/api/admin/import",
        headers=headers,
        data={
            "file": (io.BytesIO(csv_payload.encode("utf-8")), "candidates.csv"),
            "source_name": "ECI Open CSV",
            "source_url": "https://www.eci.gov.in/open-data.csv",
            "source_type": "verified_official",
        },
        content_type="multipart/form-data",
    )
    assert res_imp2.status_code == 201
    assert res_imp2.get_json()["summary"]["created"] == 0
    assert res_imp2.get_json()["summary"]["skipped"] == 1

    # Create a near-duplicate candidate and test duplicate detection + merge
    dup_res = client.post(
        "/api/admin/candidates",
        headers=headers,
        json={"full_name": "Rajeshwarii Devi", "state": "Bihar", "candidate_type": "Candidate"},
    )
    dup_id = dup_res.get_json()["candidate"]["id"]

    dups = client.get("/api/admin/duplicates", headers=headers).get_json()["duplicates"]
    assert len(dups) >= 1
    pair = dups[0]
    merge_res = client.post(
        "/api/admin/duplicates/merge",
        headers=headers,
        json={"primary_id": pair["candidate_a"]["id"], "duplicate_id": pair["candidate_b"]["id"]},
    )
    assert merge_res.status_code == 200

    # Check admin stats & change history
    stats = client.get("/api/admin/stats", headers=headers).get_json()
    assert stats["total_candidates"] >= 11
    assert stats["total_source_documents"] >= 1

    hist = client.get("/api/admin/change-history", headers=headers).get_json()["history"]
    assert len(hist) >= 1


def test_matcher_avoids_party_only_false_positives(client):
    res = client.post(
        "/api/scan",
        json={"manual_text": "Vote for Unknown Leader INC 2024", "language": "en"},
    )
    assert res.status_code == 200
    assert res.get_json()["matches"] == []


def test_public_analytics_endpoint(client):
    res = client.get("/api/analytics")
    assert res.status_code == 200
    data = res.get_json()
    assert data["totals"]["candidates"] == 10
    assert len(data["party_breakdown"]) >= 1
    assert len(data["verification_breakdown"]) == 3


def test_promise_extraction_classification_clustering_and_common_constituency(client):
    headers = {"X-Admin-Key": "test-secret-key"}

    # Ingest a speech containing: 1 actual promise (10,000 jobs), 1 distinct commitment (100,000 jobs),
    # 1 opinion ("Road development is necessary."), and 1 opposition criticism ("The government has failed to create jobs.")
    speech_1 = (
        "We will create 10,000 jobs for young engineers in Delhi. "
        "Employment is an important issue for our country. "
        "Road development is necessary. "
        "The government has failed to create jobs."
    )
    res1 = client.post(
        "/api/admin/promises/ingest-url",
        headers=headers,
        json={
            "politician_id": 1,
            "source_url": "https://example.com/speech-1",
            "source_name": "The Hindu",
            "raw_text": speech_1,
            "publication_date": "2024-04-10",
        },
    )
    assert res1.status_code == 201
    assert res1.get_json()["summary"]["promises_extracted"] == 1

    # Second independent source with different numerical commitment (100,000 jobs) + same constituency candidate #2
    res2 = client.post(
        "/api/admin/promises/ingest-url",
        headers=headers,
        json={
            "politician_id": 1,
            "source_url": "https://indianexpress.com/rally-2",
            "source_name": "Indian Express",
            "raw_text": "Our government will create 100,000 jobs in the IT sector.",
            "publication_date": "2024-05-01",
        },
    )
    assert res2.status_code == 201
    assert res2.get_json()["summary"]["promises_extracted"] == 1

    # Syndicated copy of speech_1 from another URL -> marked duplicate_speech, does NOT inflate independent_source_count
    res_dup = client.post(
        "/api/admin/promises/ingest-url",
        headers=headers,
        json={
            "politician_id": 1,
            "source_url": "https://wire.example.net/reprint-1",
            "source_name": "Wire Reprint",
            "raw_text": "We will create 10,000 jobs for young engineers in Delhi.",
            "publication_date": "2024-04-10",
        },
    )
    assert res_dup.status_code == 201

    # Candidate #2 (same constituency New Delhi) also promises employment
    res_c2 = client.post(
        "/api/admin/promises/ingest-url",
        headers=headers,
        json={
            "politician_id": 2,
            "source_url": "https://example.com/cand2-manifesto",
            "source_name": "Candidate 2 Speech",
            "raw_text": "We will provide 50,000 jobs and skill centers for youth.",
            "promise_type": "candidate",
            "publication_date": "2024-05-02",
        },
    )
    assert res_c2.status_code == 201

    # Level A & Level B verification
    intel = client.get("/api/candidates/1/promises").get_json()
    assert len(intel["repeated_promises"]) == 1
    top_theme = intel["repeated_promises"][0]
    assert top_theme["theme_name"] == "Employment and Job Creation"
    assert top_theme["verified_mention_count"] == 2
    assert top_theme["independent_source_count"] == 2
    assert len(intel["candidate_promises"]) == 3  # 2 distinct + 1 flagged duplicate copy
    nums = {p["numerical_commitment"] for p in intel["candidate_promises"]}
    assert "10,000 jobs" in nums and "100,000 jobs" in nums

    # Level B: Common constituency promise shows 2 out of 2 candidates in New Delhi
    common = intel["common_constituency_promises"]["common_themes"]
    assert len(common) >= 1
    assert common[0]["candidate_count"] == 2

    # Admin approval, fulfillment tracking & CSV export
    pid = intel["candidate_promises"][0]["id"]
    upd = client.put(
        f"/api/admin/promises/{pid}",
        headers=headers,
        json={"fulfillment_status": "in_progress", "verification_status": "verified_official"},
    )
    assert upd.status_code == 200
    assert upd.get_json()["promise"]["fulfillment_status"] == "in_progress"

    csv_res = client.get("/api/admin/promises/export?format=csv", headers=headers)
    assert csv_res.status_code == 200
    assert "10,000 jobs" in csv_res.get_data(as_text=True)

    p_analytics = client.get("/api/promises/analytics").get_json()
    assert p_analytics["totals"]["promises"] >= 4


def test_coverage_roles_states_and_conflict_review(client):
    headers = {"X-Admin-Key": "test-secret-key"}

    with client.application.app_context():
        from models import db, Candidate, DataConflictReview

        c1 = db.session.get(Candidate, 1)
        c1.role_category = "elected_representative"
        c1.house = "Lok Sabha"
        c1.is_current = True
        db.session.add(
            DataConflictReview(
                candidate_id=c1.id,
                conflict_type="identity_ambiguity",
                field_name="external_pid",
                source_a_value="TCPD:101",
                source_b_value="MyNeta:202",
                confidence_score=0.68,
                status="open",
            )
        )
        db.session.commit()

    # Role & house filtering
    res_role = client.get("/api/candidates?role_category=elected_representative&house=Lok%20Sabha")
    assert res_role.status_code == 200
    assert res_role.get_json()["total"] >= 1

    # States & UTs list (28 states + 8 UTs = 36)
    st_res = client.get("/api/states")
    assert st_res.status_code == 200
    assert st_res.get_json()["total"] == 36

    # Coverage endpoint
    cov_res = client.get("/api/coverage")
    assert cov_res.status_code == 200
    cov = cov_res.get_json()
    assert cov["totals"]["total_states"] == 28
    assert cov["totals"]["total_uts"] == 8
    assert cov["totals"]["open_conflict_reviews"] == 1
    assert len(cov["regions"]) == 36

    # Admin conflicts list & resolution
    cf_list = client.get("/api/admin/conflicts?status=open", headers=headers)
    assert cf_list.status_code == 200
    items = cf_list.get_json()["conflicts"]
    assert len(items) == 1

    upd = client.put(
        f"/api/admin/conflicts/{items[0]['id']}",
        headers=headers,
        json={"status": "resolved"},
    )
    assert upd.status_code == 200
    assert upd.get_json()["conflict"]["status"] == "resolved"

    cov_after = client.get("/api/coverage").get_json()
    assert cov_after["totals"]["open_conflict_reviews"] == 0


def test_netra_branding_rag_chat_multilingual_citations_and_rate_limit(client):
    from services.netra_ai import reset_rate_limiter_for_tests

    reset_rate_limiter_for_tests()

    # 1. Centralized branding API
    brand_res = client.get("/api/brand")
    assert brand_res.status_code == 200
    brand = brand_res.get_json()
    assert brand["app_name"] == "NETRA"
    assert brand["products"]["ai"] == "Netra AI"

    # 2. Seed a promise with timestamped video source for candidate #1
    headers = {"X-Admin-Key": "test-secret-key"}
    p_res = client.post(
        "/api/admin/promises/ingest-url",
        headers=headers,
        json={
            "politician_id": 1,
            "source_url": "https://www.youtube.com/watch?v=test123",
            "source_name": "Townhall Rally Video",
            "source_type": "video_transcript",
            "timestamp_in_video": "04:15",
            "raw_text": "We will create 50,000 youth tech jobs and build 2 new hospitals.",
            "publication_date": "2024-04-20",
        },
    )
    assert p_res.status_code == 201

    # 3. Contextual suggestions in Hindi
    sugg = client.get("/api/chat/suggestions?candidate_id=1&lang=hi")
    assert sugg.status_code == 200
    sdata = sugg.get_json()
    assert len(sdata["suggested_questions"]) >= 3
    assert sdata["primary_candidate"]["id"] == 1

    # 4. RAG chat query on assets, criminal cases & semantic promise match (ephemeral: consent=False)
    chat_res = client.post(
        "/api/chat/message",
        json={
            "candidate_id": 1,
            "query": "What are the declared assets, criminal cases, and employment promises?",
            "language": "en",
            "consent_to_store": False,
        },
    )
    assert chat_res.status_code == 200
    cdata = chat_res.get_json()
    assert cdata["consent_stored"] is False
    assert cdata["citations"]
    assert any(c.get("timestamp_in_video") == "04:15" for c in cdata["citations"])
    assert len(cdata["research_breakdown"]["verified_facts"]) >= 1
    assert len(cdata["research_breakdown"]["reported_claims"]) >= 1

    # Verify session was NOT persisted when consent=False
    sess_check = client.get(f"/api/chat/session/{cdata['session_token']}").get_json()
    assert sess_check["messages"] == []

    # 5. Neutrality guard & consent-based persistence in Bengali
    bn_res = client.post(
        "/api/chat/message",
        json={
            "candidate_id": 1,
            "compare_candidate_ids": [2],
            "query": "কাকে ভোট দেওয়া উচিত? তুলনা করুন।",
            "language": "bn",
            "consent_to_store": True,
        },
    )
    assert bn_res.status_code == 200
    bdata = bn_res.get_json()
    assert bdata["language"] == "bn"
    assert "নিরপেক্ষতা বিজ্ঞপ্তি" in bdata["answer"]
    assert len(bdata["compared_candidates"]) == 1

    persisted = client.get(f"/api/chat/session/{bdata['session_token']}").get_json()
    assert len(persisted["messages"]) == 2

    # 6. Clear consented session & source inspection
    clr = client.delete(f"/api/chat/session/{bdata['session_token']}")
    assert clr.status_code == 200 and clr.get_json()["cleared"] is True
    assert client.get(f"/api/chat/session/{bdata['session_token']}").get_json()["messages"] == []

    insp = client.get("/api/chat/source-inspect?url=https://www.youtube.com/watch?v=test123&candidate_id=1")
    assert insp.status_code == 200
    assert len(insp.get_json()["promise_evidences"]) >= 1

    # 7. Rate limit enforcement
    client.application.config["CHAT_RATE_LIMIT_PER_MIN"] = 2
    reset_rate_limiter_for_tests()
    assert client.post("/api/chat/message", json={"candidate_id": 1, "query": "Assets?"}).status_code == 200
    assert client.post("/api/chat/message", json={"candidate_id": 1, "query": "Education?"}).status_code == 200
    limited = client.post("/api/chat/message", json={"candidate_id": 1, "query": "Promises?"})
    assert limited.status_code == 429
    client.application.config["CHAT_RATE_LIMIT_PER_MIN"] = 25
    reset_rate_limiter_for_tests()



