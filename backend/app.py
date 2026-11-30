import csv
import io
import os
import threading
import uuid
from functools import wraps
from pathlib import Path
from flask import Flask, Response, jsonify, request
from flask_cors import CORS
from sqlalchemy import and_, case, func, or_, text

from config import Config
from models import (
    db,
    StateUT,
    Party,
    Constituency,
    Election,
    Candidate,
    CandidateElectionRecord,
    CandidateAffidavit,
    ParliamentaryRecord,
    ParliamentMember,
    StateAssemblyMember,
    Minister,
    PoliticalOffice,
    Source,
    SourceRegistry,
    SourceDocument,
    DataSyncJob,
    DataChangeHistory,
    GeographicCoverage,
    DataConflictReview,
    MatchFeedback,
    AuditLog,
    PoliticalPromise,
    PromiseSource,
    PromiseTheme,
    PromiseThemeMatch,
    PromiseAggregation,
    PromiseResearchJob,
    ChatSession,
    ChatMessage,
)
from seed import seed_database
from services.ocr_pipeline import preprocess_image, run_ocr, extract_entities
from services.matcher import match_candidates
from services.source_registry import ensure_default_sources, check_source_health, discover_online_sources
from services.document_extractor import (
    compute_sha256,
    parse_csv_candidates,
    parse_json_candidates,
)
from services.deduplicator import detect_duplicate_candidates, merge_candidates
from services.sync_engine import enqueue_sync_job, ingest_candidate_records
from services.live_fetcher import fetch_and_ingest_indian_politician, enrich_existing_candidate
from services.face_recognizer import match_faces_in_poster
from services.india_bulk_ingestor import (
    compute_database_coverage_stats,
    ensure_states_seeded,
    recompute_geographic_coverage,
)
from services.promise_intelligence import (
    enqueue_promise_research,
    get_constituency_common_promises,
    get_politician_promise_intelligence,
    ingest_url_or_text_for_promises,
    recompute_aggregations_for_politician,
    research_politician_promises,
)
from services.netra_ai import (
    check_rate_limit,
    generate_suggested_questions,
    inspect_source_details,
    run_netra_ai_research,
)


def create_app(test_config: dict | None = None) -> Flask:
    app = Flask(__name__)
    app.config.from_object(Config)
    if test_config:
        app.config.update(test_config)

    CORS(app)
    db.init_app(app)

    upload_dir = Path(app.config["UPLOAD_DIR"])
    upload_dir.mkdir(parents=True, exist_ok=True)

    with app.app_context():
        if db.engine.dialect.name == "sqlite" and not app.config.get("TESTING"):
            db.session.execute(text("PRAGMA journal_mode=WAL"))
            db.session.execute(text("PRAGMA synchronous=NORMAL"))
            db.session.execute(text("PRAGMA busy_timeout=15000"))
            db.session.commit()
        db.create_all()
        ensure_default_sources()
        ensure_states_seeded()
        if not app.config.get("TESTING"):
            seed_database()

        if app.config.get("AUTO_BOOTSTRAP_INDIA") and not app.config.get("TESTING"):
            needs_bulk = Candidate.query.count() < 100
            flagship_names = [
                "Narendra Modi",
                "Rahul Gandhi",
                "Mamata Banerjee",
                "Amit Shah",
                "Arvind Kejriwal",
                "Yogi Adityanath",
                "M. K. Stalin",
                "Shashi Tharoor",
                "Suvendu Adhikari",
            ]
            needs_flagship = (
                Candidate.query.filter(
                    Candidate.full_name.in_(flagship_names),
                    or_(Candidate.photograph_url.is_(None), Candidate.biography.is_(None)),
                ).count()
                > 0
            )
            if needs_bulk or needs_flagship:
                def _bootstrap_recent_india(run_bulk: bool = needs_bulk):
                    import gc

                    with app.app_context():
                        try:
                            if run_bulk:
                                from services.india_bulk_ingestor import (
                                    ingest_rajya_sabha_csv,
                                    ingest_tcpd_dataset,
                                    ingest_wikidata_executives_and_legislators,
                                )

                                ingest_tcpd_dataset(
                                    "https://raw.githubusercontent.com/in-rolls/eci_results/main/data/release/GE_2024.csv.gz",
                                    "ECI General Election 2024 Results (in-rolls)",
                                    default_election_type="Lok Sabha",
                                    source_code="in_rolls_ge_2024",
                                )
                                gc.collect()
                                ingest_tcpd_dataset(
                                    "https://raw.githubusercontent.com/in-rolls/eci_results/main/data/release/AE_2023_2026.csv.gz",
                                    "ECI State Assembly Results 2023-2026 (in-rolls)",
                                    default_election_type="Vidhan Sabha",
                                    source_code="in_rolls_ae_2023_2026",
                                )
                                gc.collect()
                                ingest_rajya_sabha_csv(
                                    "https://raw.githubusercontent.com/tcpd/rs-data-release/main/TCPD_RSD_1.30_1952_20-07-2022_release.csv",
                                    "TCPD Rajya Sabha Members (1952-2022)",
                                )
                                gc.collect()
                                ingest_wikidata_executives_and_legislators(limit=1500)
                                recompute_geographic_coverage()

                            for fname in flagship_names:
                                c_hit = (
                                    Candidate.query.filter(Candidate.full_name.ilike(fname))
                                    .order_by(Candidate.id.asc())
                                    .first()
                                )
                                if c_hit:
                                    enrich_existing_candidate(c_hit)
                                    if PoliticalPromise.query.filter_by(politician_id=c_hit.id).count() == 0:
                                        try:
                                            research_politician_promises(c_hit)
                                        except Exception:
                                            db.session.rollback()
                                else:
                                    fetch_and_ingest_indian_politician(fname)
                        except Exception:
                            db.session.rollback()

                threading.Thread(target=_bootstrap_recent_india, daemon=True).start()

    def require_admin(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            expected = app.config.get("ADMIN_API_KEY") or ""
            key = request.headers.get("X-Admin-Key", "")
            if not expected or not key or key != expected:
                return jsonify({"error": "Unauthorized admin access"}), 401
            return fn(*args, **kwargs)

        return wrapper

    def log_audit(action: str, entity_type: str, entity_id: int | None, details: str):
        db.session.add(
            AuditLog(
                action=action,
                entity_type=entity_type,
                entity_id=entity_id,
                details=details,
                actor="admin",
            )
        )

    @app.get("/api/health")
    def health():
        return jsonify(
            {
                "status": "ok",
                "service": app.config["BRANDING"]["api_service"],
                "app_name": app.config["BRANDING"]["app_name"],
            }
        )

    @app.get("/api/analytics")
    def public_analytics():
        total_candidates = Candidate.query.count()
        total_parties = Party.query.count()
        total_elections = Election.query.count()
        total_sources = Source.query.count()
        total_affidavits = CandidateAffidavit.query.count()
        total_parl = ParliamentaryRecord.query.count() + ParliamentMember.query.count()
        total_records = total_affidavits + total_parl + CandidateElectionRecord.query.count() + total_sources

        # Party-wise representation (SQL aggregation)
        party_rows = (
            db.session.query(func.coalesce(Party.party_abbreviation, "IND"), func.count(Candidate.id))
            .outerjoin(Party, Candidate.party_id == Party.id)
            .group_by(func.coalesce(Party.party_abbreviation, "IND"))
            .order_by(func.count(Candidate.id).desc())
            .all()
        )
        top_parties = [{"label": abbr or "IND", "count": cnt} for abbr, cnt in party_rows[:4]]
        others_count = sum(cnt for _, cnt in party_rows[4:])
        if others_count > 0:
            top_parties.append({"label": "Others", "count": others_count})

        # Verification status breakdown
        verified = Candidate.query.filter_by(verification_status="verified_official").count()
        secondary = Candidate.query.filter_by(verification_status="secondary_public").count()
        awaiting = max(0, total_candidates - verified - secondary)

        # State distribution (SQL aggregation)
        state_rows = (
            db.session.query(func.coalesce(Candidate.state, "Unknown"), func.count(Candidate.id))
            .group_by(func.coalesce(Candidate.state, "Unknown"))
            .order_by(func.count(Candidate.id).desc())
            .limit(6)
            .all()
        )
        top_states = [{"state": st or "Unknown", "count": cnt} for st, cnt in state_rows]

        recent_changes = DataChangeHistory.query.order_by(DataChangeHistory.changed_at.desc()).limit(6).all()

        return jsonify(
            {
                "totals": {
                    "candidates": total_candidates,
                    "parties": total_parties,
                    "elections": total_elections,
                    "sources": total_sources,
                    "public_records": total_records,
                    "verified": verified,
                    "secondary": secondary,
                    "awaiting": awaiting,
                },
                "party_breakdown": top_parties,
                "verification_breakdown": [
                    {"label": "ECI / Official", "count": verified},
                    {"label": "Secondary Public", "count": secondary},
                    {"label": "Awaiting Check", "count": awaiting},
                ],
                "state_breakdown": top_states,
                "recent_updates": [c.to_dict() for c in recent_changes],
            }
        )

    @app.get("/api/parties")
    def list_parties():
        q = (request.args.get("q") or "").strip()
        all_flag = request.args.get("all", "false").lower() == "true"
        limit = request.args.get("limit", default=400, type=int)
        query = Party.query.order_by(Party.party_name.asc())
        if q:
            like_q = f"%{q}%"
            query = query.filter(or_(Party.party_name.ilike(like_q), Party.party_abbreviation.ilike(like_q)))
        if not all_flag and limit > 0:
            query = query.limit(limit)
        parties = query.all()
        return jsonify({"parties": [p.to_dict() for p in parties]})

    @app.get("/api/constituencies")
    def list_constituencies():
        q = (request.args.get("q") or "").strip()
        state = (request.args.get("state") or "").strip()
        all_flag = request.args.get("all", "false").lower() == "true"
        limit = request.args.get("limit", default=1000, type=int)
        query = Constituency.query.order_by(Constituency.constituency_name.asc())
        if q:
            query = query.filter(Constituency.constituency_name.ilike(f"%{q}%"))
        if state:
            query = query.filter(Constituency.state.ilike(f"%{state}%"))
        if not all_flag and not state and not q and limit > 0:
            query = query.limit(limit)
        constituencies = query.all()
        return jsonify({"constituencies": [c.to_dict() for c in constituencies]})

    @app.get("/api/candidates")
    @app.get("/api/candidates/search")
    def list_candidates():
        q = (request.args.get("q") or "").strip()
        state = (request.args.get("state") or "").strip()
        party_id = request.args.get("party_id", type=int)
        party_q = (request.args.get("party") or "").strip()
        constituency_id = request.args.get("constituency_id", type=int)
        constituency_q = (request.args.get("constituency") or "").strip()
        candidate_type = (request.args.get("candidate_type") or "").strip()
        role_category = (request.args.get("role_category") or "").strip()
        house = (request.args.get("house") or "").strip()
        is_current = (request.args.get("is_current") or "").strip().lower()
        verified = (request.args.get("verified") or "").strip().lower()
        election_year = request.args.get("election_year", type=int)
        election_type = (request.args.get("election_type") or "").strip()
        page = max(1, request.args.get("page", default=1, type=int))
        per_page = min(100, max(1, request.args.get("per_page", default=50, type=int)))

        query = Candidate.query.outerjoin(Party).outerjoin(Constituency)
        if q:
            like_q = f"%{q}%"
            query = query.filter(
                or_(
                    Candidate.full_name.ilike(like_q),
                    Candidate.aliases.ilike(like_q),
                    Candidate.state.ilike(like_q),
                    Party.party_name.ilike(like_q),
                    Party.party_abbreviation.ilike(like_q),
                    Constituency.constituency_name.ilike(like_q),
                )
            )
        if state:
            query = query.filter(Candidate.state.ilike(f"%{state}%"))
        if party_id:
            query = query.filter(Candidate.party_id == party_id)
        if party_q:
            query = query.filter(
                or_(Party.party_name.ilike(f"%{party_q}%"), Party.party_abbreviation.ilike(f"%{party_q}%"))
            )
        if constituency_id:
            query = query.filter(Candidate.constituency_id == constituency_id)
        if constituency_q:
            query = query.filter(Constituency.constituency_name.ilike(f"%{constituency_q}%"))
        if candidate_type:
            query = query.filter(Candidate.candidate_type.ilike(candidate_type))
        if role_category:
            query = query.filter(Candidate.role_category == role_category)
        if house:
            query = query.filter(Candidate.house.ilike(f"%{house}%"))
        if is_current in {"true", "1", "yes"}:
            query = query.filter(Candidate.is_current.is_(True))
        elif is_current in {"false", "0", "no"}:
            query = query.filter(Candidate.is_current.is_(False))
        if verified in {"true", "1", "yes"}:
            query = query.filter(Candidate.verification_status == "verified_official")

        joined_elections = False
        if election_year or election_type:
            joined_elections = True
            query = query.join(CandidateElectionRecord, Candidate.id == CandidateElectionRecord.candidate_id).join(
                Election, CandidateElectionRecord.election_id == Election.id
            )
            if election_year:
                query = query.filter(Election.election_year == election_year)
            if election_type:
                query = query.filter(Election.election_type.ilike(f"%{election_type}%"))

        if joined_elections:
            query = query.distinct()
        photo_rank = case(
            (and_(Candidate.photograph_url.isnot(None), Candidate.photograph_url != ""), 0),
            else_=1,
        )
        if q:
            name_rank = case(
                (Candidate.full_name.ilike(f"{q}%"), 0),
                (Candidate.full_name.ilike(f"%{q}%"), 1),
                else_=2,
            )
            query = query.order_by(name_rank, photo_rank, Candidate.is_current.desc(), Candidate.full_name.asc())
        else:
            query = query.order_by(photo_rank, Candidate.is_current.desc(), Candidate.full_name.asc())
        total = query.count()

        # Live online discovery fallback when searching for a politician not yet in local DB
        online_param = request.args.get("online", "auto").lower()
        should_fetch_online = (
            not app.config.get("TESTING")
            and q
            and len(q) >= 5
            and (online_param == "true" or (online_param == "auto" and total == 0))
        )
        if should_fetch_online:
            fetched = fetch_and_ingest_indian_politician(q, force=(online_param == "true"))
            if fetched:
                total = query.count()

        results = query.offset((page - 1) * per_page).limit(per_page).all()
        return jsonify(
            {
                "candidates": [c.to_summary_dict() for c in results],
                "total": total,
                "page": page,
                "per_page": per_page,
                "total_pages": max(1, (total + per_page - 1) // per_page),
            }
        )

    @app.get("/api/candidates/<int:candidate_id>")
    def get_candidate(candidate_id: int):
        cand = db.session.get(Candidate, candidate_id)
        if not cand:
            return jsonify({"error": "Candidate not found"}), 404
        if not app.config.get("TESTING") and (
            not cand.affidavits
            or not cand.constituency_id
            or not cand.biography
            or not cand.photograph_url
            or len(cand.election_records) < 2
        ):
            enrich_existing_candidate(cand)
        return jsonify({"candidate": cand.to_report_card_dict()})

    @app.get("/api/candidates/<int:candidate_id>/elections")
    def get_candidate_elections(candidate_id: int):
        cand = db.session.get(Candidate, candidate_id)
        if not cand:
            return jsonify({"error": "Candidate not found"}), 404
        return jsonify({"candidate_id": cand.id, "elections": [e.to_dict() for e in cand.election_records]})

    @app.get("/api/candidates/<int:candidate_id>/affidavits")
    def get_candidate_affidavits(candidate_id: int):
        cand = db.session.get(Candidate, candidate_id)
        if not cand:
            return jsonify({"error": "Candidate not found"}), 404
        return jsonify({"candidate_id": cand.id, "affidavits": [a.to_dict() for a in cand.affidavits]})

    @app.get("/api/candidates/<int:candidate_id>/parliamentary-records")
    def get_candidate_parliamentary_records(candidate_id: int):
        cand = db.session.get(Candidate, candidate_id)
        if not cand:
            return jsonify({"error": "Candidate not found"}), 404
        return jsonify(
            {
                "candidate_id": cand.id,
                "parliamentary_records": [p.to_dict() for p in cand.parliamentary_records],
            }
        )

    @app.get("/api/compare")
    @app.get("/api/candidates/compare")
    def compare_candidates():
        id_a = request.args.get("a", type=int)
        id_b = request.args.get("b", type=int)
        if not id_a or not id_b:
            return jsonify({"error": "Both 'a' and 'b' candidate IDs are required"}), 400
        cand_a = db.session.get(Candidate, id_a)
        cand_b = db.session.get(Candidate, id_b)
        if not cand_a or not cand_b:
            return jsonify({"error": "One or both candidates not found"}), 404

        return jsonify(
            {
                "candidate_a": cand_a.to_report_card_dict(),
                "candidate_b": cand_b.to_report_card_dict(),
                "disclaimer": (
                    "This comparison presents publicly declared and recorded facts neutrally. "
                    "It does not rank or endorse either candidate."
                ),
            }
        )

    @app.post("/api/scan")
    @app.post("/api/poster/scan")
    def scan_poster():
        """
        Accepts either a multipart poster image ('image'), optional 'manual_text',
        'language' (auto|en|hi|bn), 'rotate' (degrees), and 'keep_image' (false by default).
        """
        language = request.form.get("language", "auto") if request.form else "auto"
        manual_text = (request.form.get("manual_text") or "").strip() if request.form else ""
        rotate_deg = int(request.form.get("rotate", 0)) if request.form and request.form.get("rotate") else 0
        keep_image = (request.form.get("keep_image", "false").lower() == "true") if request.form else False

        if not request.files and request.is_json:
            payload = request.get_json(silent=True) or {}
            manual_text = (payload.get("manual_text") or "").strip()
            language = payload.get("language", "auto")

        scan_id = None
        raw_bytes: bytes | None = None
        ocr_result = {"text": "", "engine": "manual", "warning": None}

        if "image" in request.files:
            file = request.files["image"]
            if not file or not file.filename:
                return jsonify({"error": "Empty image upload"}), 400
            ext = file.filename.rsplit(".", 1)[-1].lower() if "." in file.filename else ""
            if ext and ext not in app.config["ALLOWED_EXTENSIONS"] and ext != "blob":
                return jsonify({"error": "Unsupported file type. Use PNG, JPG, JPEG, or WEBP."}), 400

            raw_bytes = file.read()
            try:
                processed = preprocess_image(raw_bytes, rotate_deg=rotate_deg, enhance=False)
            except Exception:
                return jsonify({"error": "Could not decode uploaded image. Please upload a valid PNG or JPG poster."}), 400
            ocr_result = run_ocr(processed, language=language)

            if keep_image:
                scan_id = f"{uuid.uuid4().hex}.png"
                processed.save(upload_dir / scan_id, format="PNG")

        combined_text = manual_text or ocr_result["text"]
        known_constituencies = sorted(
            {r[0] for r in db.session.query(Constituency.constituency_name).all() if r[0]}
        )
        cand_total = Candidate.query.count()
        if cand_total <= 500:
            all_candidates = Candidate.query.all()
            known_names = []
            for c in all_candidates:
                known_names.append(c.full_name)
                if c.aliases:
                    known_names.extend([a.strip() for a in c.aliases.split(",") if a.strip()])
            extracted = extract_entities(
                combined_text,
                known_constituencies=known_constituencies,
                known_candidate_names=known_names,
            )
            matches = match_candidates(extracted, all_candidates)
        else:
            import re as _re

            # Scalable SQL shortlisting for 100k+ database without loading full table
            extracted = extract_entities(
                combined_text,
                known_constituencies=known_constituencies,
                known_candidate_names=None,
            )
            shortlist_map: dict[int, Candidate] = {}
            for name_phrase in (extracted.get("candidate_names") or [])[:5]:
                for c in Candidate.query.filter(Candidate.full_name.ilike(f"%{name_phrase}%")).limit(30).all():
                    shortlist_map[c.id] = c
            tokens = [
                t
                for t in _re.findall(r"[A-Za-z\u0900-\u0DFF]{4,}", combined_text)
                if t.lower() not in {"vote", "party", "sabha", "india", "election", "member", "minister"}
            ]
            for tok in tokens[:8]:
                for c in Candidate.query.filter(
                    or_(Candidate.full_name.ilike(f"%{tok}%"), Candidate.aliases.ilike(f"%{tok}%"))
                ).limit(20).all():
                    shortlist_map[c.id] = c
            for con_name in (extracted.get("constituencies") or [])[:4]:
                for c in (
                    Candidate.query.join(Constituency)
                    .filter(Constituency.constituency_name.ilike(f"%{con_name}%"))
                    .limit(30)
                    .all()
                ):
                    shortlist_map[c.id] = c
            for c in (
                Candidate.query.filter(Candidate.photograph_url.isnot(None), Candidate.photograph_url != "")
                .limit(120)
                .all()
            ):
                shortlist_map.setdefault(c.id, c)

            all_candidates = list(shortlist_map.values())
            matches = match_candidates(extracted, all_candidates)

        # If no confident match in local DB and poster OCR extracted candidate name(s),
        # query live Wikidata/Wikipedia records for real Indian politicians.
        if (not matches or matches[0]["confidence"] < 55) and not app.config.get("TESTING"):
            newly_ingested = False
            for cand_name in extracted.get("candidate_names", [])[:2]:
                if fetch_and_ingest_indian_politician(cand_name):
                    newly_ingested = True
            if newly_ingested:
                if cand_total <= 500:
                    all_candidates = Candidate.query.all()
                else:
                    all_candidates = Candidate.query.order_by(Candidate.id.desc()).limit(200).all()
                matches = match_candidates(extracted, all_candidates)

        # Facial recognition pass on uploaded poster image
        face_info = {"enabled": False, "faces_detected": 0, "face_matches_count": 0}
        if raw_bytes and not app.config.get("TESTING"):
            face_candidates = (
                Candidate.query.filter(Candidate.photograph_url.isnot(None), Candidate.photograph_url != "")
                .limit(200)
                .all()
            )
            face_res = match_faces_in_poster(raw_bytes, face_candidates or all_candidates)
            face_matches = face_res.get("matches", [])
            face_info = {
                "enabled": face_res.get("enabled", False),
                "faces_detected": face_res.get("faces_detected", 0),
                "face_matches_count": len(face_matches),
            }
            if face_matches:
                by_id = {m["candidate"]["id"]: m for m in matches}
                for fm in face_matches:
                    cid = fm["candidate"]["id"]
                    if cid in by_id:
                        existing_m = by_id[cid]
                        if "face_recognition" not in existing_m["matched_signals"]:
                            existing_m["matched_signals"].append("face_recognition")
                        existing_m["confidence"] = min(
                            99, max(existing_m["confidence"], fm["confidence"]) + 15
                        )
                        existing_m["confidence_label"] = (
                            "High" if existing_m["confidence"] >= 70 else "Medium"
                        )
                        existing_m["face_similarity"] = fm.get("face_similarity")
                    else:
                        by_id[cid] = fm
                matches = sorted(by_id.values(), key=lambda x: x["confidence"], reverse=True)[:8]

        return jsonify(
            {
                "scan_id": scan_id,
                "ocr_engine": ocr_result["engine"],
                "ocr_warning": ocr_result["warning"],
                "face_recognition": face_info,
                "extracted": extracted,
                "matches": matches,
                "requires_confirmation": True,
            }
        )

    @app.delete("/api/scan/<scan_id>")
    def delete_scan_image(scan_id: str):
        safe_name = Path(scan_id).name
        target = upload_dir / safe_name
        if target.exists() and target.is_file():
            target.unlink()
            return jsonify({"deleted": True, "scan_id": safe_name})
        return jsonify({"deleted": False, "message": "Image not found or already deleted"}), 404

    @app.post("/api/match/feedback")
    def submit_match_feedback():
        data = request.get_json(silent=True) or {}
        fb = MatchFeedback(
            extracted_text=data.get("extracted_text"),
            suggested_candidate_id=data.get("suggested_candidate_id"),
            correct_candidate_name=data.get("correct_candidate_name"),
            notes=data.get("notes"),
        )
        db.session.add(fb)
        db.session.commit()
        return jsonify({"feedback": fb.to_dict()}), 201

    # ---------------- ADMIN ROUTES ---------------- #

    @app.post("/api/admin/candidates")
    @require_admin
    def admin_create_candidate():
        data = request.get_json(silent=True) or {}
        if not data.get("full_name") or not data.get("state"):
            return jsonify({"error": "full_name and state are required"}), 400

        cand = Candidate(
            full_name=data["full_name"].strip(),
            aliases=data.get("aliases"),
            party_id=data.get("party_id"),
            constituency_id=data.get("constituency_id"),
            state=data["state"].strip(),
            candidate_type=data.get("candidate_type", "Candidate"),
            photograph_url=data.get("photograph_url"),
            biography=data.get("biography"),
            previous_offices=data.get("previous_offices"),
            party_history=data.get("party_history"),
            verification_status=data.get("verification_status", "awaiting_verification"),
        )
        db.session.add(cand)
        db.session.flush()
        log_audit("create_candidate", "candidate", cand.id, f"Created {cand.full_name}")
        db.session.commit()
        if not app.config.get("TESTING"):
            enqueue_promise_research(app, "politician", cand.id, cand.full_name, async_exec=True)
        return jsonify({"candidate": cand.to_report_card_dict()}), 201

    @app.put("/api/admin/candidates/<int:candidate_id>")
    @require_admin
    def admin_update_candidate(candidate_id: int):
        cand = db.session.get(Candidate, candidate_id)
        if not cand:
            return jsonify({"error": "Candidate not found"}), 404
        data = request.get_json(silent=True) or {}
        for field in (
            "full_name",
            "aliases",
            "party_id",
            "constituency_id",
            "state",
            "candidate_type",
            "photograph_url",
            "biography",
            "previous_offices",
            "party_history",
            "verification_status",
        ):
            if field in data:
                setattr(cand, field, data[field])

        log_audit("update_candidate", "candidate", cand.id, f"Updated fields for {cand.full_name}")
        db.session.commit()
        return jsonify({"candidate": cand.to_report_card_dict()})

    @app.post("/api/admin/candidates/<int:candidate_id>/affidavits")
    @require_admin
    def admin_add_affidavit(candidate_id: int):
        cand = db.session.get(Candidate, candidate_id)
        if not cand:
            return jsonify({"error": "Candidate not found"}), 404
        data = request.get_json(silent=True) or {}
        aff = CandidateAffidavit(
            candidate_id=cand.id,
            declaration_year=int(data.get("declaration_year", 2024)),
            education=data.get("education"),
            education_institution=data.get("education_institution"),
            education_year=data.get("education_year"),
            profession=data.get("profession"),
            business_interests=data.get("business_interests"),
            movable_assets=data.get("movable_assets"),
            immovable_assets=data.get("immovable_assets"),
            declared_assets=data.get("declared_assets"),
            declared_liabilities=data.get("declared_liabilities"),
            declared_criminal_cases=data.get("declared_criminal_cases", []),
            source_url=data.get("source_url"),
            verification_status=data.get("verification_status", "verified_official"),
        )
        db.session.add(aff)
        db.session.flush()
        log_audit("add_affidavit", "affidavit", aff.id, f"Added {aff.declaration_year} affidavit for {cand.full_name}")
        db.session.commit()
        return jsonify({"affidavit": aff.to_dict()}), 201

    @app.post("/api/admin/candidates/<int:candidate_id>/sources")
    @require_admin
    def admin_add_source(candidate_id: int):
        cand = db.session.get(Candidate, candidate_id)
        if not cand:
            return jsonify({"error": "Candidate not found"}), 404
        data = request.get_json(silent=True) or {}
        if not data.get("source_name") or not data.get("source_url"):
            return jsonify({"error": "source_name and source_url are required"}), 400
        src = Source(
            candidate_id=cand.id,
            source_name=data["source_name"],
            source_url=data["source_url"],
            source_type=data.get("source_type", "verified_official"),
        )
        db.session.add(src)
        db.session.flush()
        log_audit("add_source", "source", src.id, f"Added source {src.source_name} for {cand.full_name}")
        db.session.commit()
        return jsonify({"source": src.to_dict()}), 201

    @app.get("/api/admin/feedback")
    @require_admin
    def admin_list_feedback():
        items = MatchFeedback.query.order_by(MatchFeedback.created_at.desc()).all()
        return jsonify({"feedback": [f.to_dict() for f in items]})

    @app.put("/api/admin/feedback/<int:feedback_id>")
    @require_admin
    def admin_resolve_feedback(feedback_id: int):
        fb = db.session.get(MatchFeedback, feedback_id)
        if not fb:
            return jsonify({"error": "Feedback not found"}), 404
        data = request.get_json(silent=True) or {}
        fb.status = data.get("status", "resolved")
        log_audit("resolve_feedback", "match_feedback", fb.id, f"Marked feedback #{fb.id} as {fb.status}")
        db.session.commit()
        return jsonify({"feedback": fb.to_dict()})

    @app.get("/api/admin/audit-logs")
    @require_admin
    def admin_audit_logs():
        logs = AuditLog.query.order_by(AuditLog.created_at.desc()).limit(100).all()
        return jsonify({"logs": [l.to_dict() for l in logs]})

    @app.get("/api/admin/stats")
    @require_admin
    def admin_stats():
        total_candidates = Candidate.query.count()
        total_parties = Party.query.count()
        total_elections = Election.query.count()
        total_documents = SourceDocument.query.count()
        verified_records = Candidate.query.filter_by(verification_status="verified_official").count()
        unverified_records = total_candidates - verified_records
        failed_jobs = DataSyncJob.query.filter_by(status="failed").count()
        last_job = DataSyncJob.query.order_by(DataSyncJob.started_at.desc()).first()
        duplicates = detect_duplicate_candidates()

        return jsonify(
            {
                "total_candidates": total_candidates,
                "total_parties": total_parties,
                "total_elections": total_elections,
                "total_source_documents": total_documents,
                "verified_records": verified_records,
                "unverified_records": unverified_records,
                "duplicate_candidates": len(duplicates),
                "failed_ingestion_jobs": failed_jobs,
                "last_sync_at": last_job.completed_at.isoformat() if last_job and last_job.completed_at else None,
            }
        )

    @app.get("/api/admin/source-health")
    @require_admin
    def admin_source_health():
        refresh = request.args.get("refresh", "false").lower() == "true"
        sources = SourceRegistry.query.order_by(SourceRegistry.id.asc()).all()
        if refresh:
            for src in sources:
                check_source_health(src)
        return jsonify({"sources": [s.to_dict() for s in sources]})

    @app.post("/api/admin/sync")
    @require_admin
    def admin_trigger_sync():
        data = request.get_json(silent=True) or {}
        source_code = data.get("source_code", "lok_sabha")
        dataset_url = data.get("dataset_url")
        async_exec = bool(data.get("async", True))
        job = enqueue_sync_job(
            app,
            source_code=source_code,
            trigger_type="manual",
            dataset_url=dataset_url,
            async_exec=async_exec,
        )
        log_audit("trigger_sync", "data_sync_job", job.id, f"Triggered sync for {source_code}")
        db.session.commit()
        return jsonify({"job": job.to_dict()}), 202

    @app.get("/api/admin/sync-status")
    @require_admin
    def admin_sync_status():
        jobs = DataSyncJob.query.order_by(DataSyncJob.started_at.desc()).limit(30).all()
        return jsonify({"jobs": [j.to_dict() for j in jobs]})

    @app.post("/api/admin/jobs/<int:job_id>/retry")
    @require_admin
    def admin_retry_job(job_id: int):
        old_job = db.session.get(DataSyncJob, job_id)
        if not old_job:
            return jsonify({"error": "Sync job not found"}), 404
        new_job = enqueue_sync_job(app, source_code=old_job.source_code, trigger_type="retry", async_exec=True)
        log_audit("retry_sync_job", "data_sync_job", new_job.id, f"Retried job #{job_id}")
        db.session.commit()
        return jsonify({"job": new_job.to_dict()}), 202

    @app.post("/api/admin/import")
    @require_admin
    def admin_import_dataset():
        source_name = request.form.get("source_name") or "Admin Dataset Import"
        source_url = request.form.get("source_url") or "https://www.eci.gov.in/"
        source_type = request.form.get("source_type") or "secondary_public"

        if "file" in request.files:
            file = request.files["file"]
            raw_bytes = file.read()
            text = raw_bytes.decode("utf-8", errors="replace")
            c_hash = compute_sha256(raw_bytes)
            if file.filename.lower().endswith(".json"):
                records = parse_json_candidates(text)
                doc_type = "json"
            else:
                records = parse_csv_candidates(text)
                doc_type = "csv"
        elif request.is_json:
            payload = request.get_json(silent=True) or {}
            source_name = payload.get("source_name", source_name)
            source_url = payload.get("source_url", source_url)
            source_type = payload.get("source_type", source_type)
            records = payload.get("candidates") or []
            c_hash = compute_sha256(str(records))
            doc_type = "json"
        else:
            return jsonify({"error": "Upload a CSV/JSON file or send JSON 'candidates' array"}), 400

        summary = ingest_candidate_records(
            records=records,
            source_name=source_name,
            source_url=source_url,
            source_type=source_type,
            content_hash=c_hash,
            document_type=doc_type,
            actor="admin_import",
        )
        log_audit("import_dataset", "source_document", None, f"Imported {summary['created']} created, {summary['updated']} updated, {summary['skipped']} skipped")
        db.session.commit()
        return jsonify({"summary": summary}), 201

    @app.get("/api/admin/duplicates")
    @require_admin
    def admin_list_duplicates():
        return jsonify({"duplicates": detect_duplicate_candidates()})

    @app.post("/api/admin/duplicates/merge")
    @require_admin
    def admin_merge_duplicates():
        data = request.get_json(silent=True) or {}
        primary_id = data.get("primary_id")
        duplicate_id = data.get("duplicate_id")
        if not primary_id or not duplicate_id:
            return jsonify({"error": "primary_id and duplicate_id are required"}), 400
        try:
            merged = merge_candidates(int(primary_id), int(duplicate_id), actor="admin")
            log_audit("merge_candidates", "candidate", merged.id, f"Merged #{duplicate_id} into #{primary_id}")
            db.session.commit()
            return jsonify({"candidate": merged.to_report_card_dict()})
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400

    @app.get("/api/admin/change-history")
    @require_admin
    def admin_change_history():
        items = DataChangeHistory.query.order_by(DataChangeHistory.changed_at.desc()).limit(100).all()
        return jsonify({"history": [h.to_dict() for h in items]})

    @app.get("/api/admin/documents")
    @require_admin
    def admin_source_documents():
        docs = SourceDocument.query.order_by(SourceDocument.date_fetched.desc()).limit(100).all()
        return jsonify({"documents": [d.to_dict() for d in docs]})

    # ---------------- PROMISE INTELLIGENCE ROUTES ---------------- #

    @app.get("/api/candidates/<int:candidate_id>/promises")
    def get_candidate_promises(candidate_id: int):
        cand = db.session.get(Candidate, candidate_id)
        if not cand:
            return jsonify({"error": "Candidate not found"}), 404
        # Trigger live promise discovery on first inspection if candidate has zero promises yet
        if (
            not app.config.get("TESTING")
            and PoliticalPromise.query.filter_by(politician_id=cand.id).count() == 0
        ):
            try:
                research_politician_promises(cand)
            except Exception:
                db.session.rollback()
        return jsonify(get_politician_promise_intelligence(candidate_id))

    @app.get("/api/constituencies/<int:constituency_id>/common-promises")
    def get_constituency_promises(constituency_id: int):
        return jsonify(get_constituency_common_promises(constituency_id))

    @app.get("/api/promises/themes")
    def list_promise_themes():
        themes = PromiseTheme.query.order_by(PromiseTheme.theme_name.asc()).all()
        return jsonify({"themes": [t.to_dict() for t in themes]})

    @app.get("/api/promises/analytics")
    def public_promise_analytics():
        all_p = PoliticalPromise.query.filter(PoliticalPromise.verification_status != "rejected").all()
        verified = sum(1 for p in all_p if p.verification_status in ("verified_official", "secondary_public"))
        unverified = len(all_p) - verified

        cat_counts: dict[str, int] = {}
        fulfill_counts: dict[str, int] = {}
        for p in all_p:
            cat_counts[p.promise_category] = cat_counts.get(p.promise_category, 0) + 1
            fulfill_counts[p.fulfillment_status] = fulfill_counts.get(p.fulfillment_status, 0) + 1

        top_categories = [
            {"category": k, "count": v}
            for k, v in sorted(cat_counts.items(), key=lambda kv: kv[1], reverse=True)[:6]
        ]
        fulfillment_breakdown = [
            {"label": k.replace("_", " ").title(), "status": k, "count": v}
            for k, v in sorted(fulfill_counts.items(), key=lambda kv: kv[1], reverse=True)
        ]
        top_themes = (
            PromiseAggregation.query.order_by(PromiseAggregation.rank_score.desc()).limit(8).all()
        )

        return jsonify(
            {
                "totals": {
                    "promises": len(all_p),
                    "verified_promises": verified,
                    "unverified_promises": unverified,
                    "themes": PromiseTheme.query.count(),
                    "sources": PromiseSource.query.count(),
                    "politicians_analyzed": len({p.politician_id for p in all_p if p.politician_id}),
                },
                "top_categories": top_categories,
                "fulfillment_breakdown": fulfillment_breakdown,
                "top_repeated_themes": [t.to_dict() for t in top_themes],
            }
        )

    @app.get("/api/admin/promises/stats")
    @require_admin
    def admin_promise_stats():
        total_promises = PoliticalPromise.query.count()
        verified = PoliticalPromise.query.filter(
            PoliticalPromise.verification_status.in_(["verified_official", "secondary_public"])
        ).count()
        unverified = PoliticalPromise.query.filter_by(verification_status="awaiting_verification").count()
        dup_speeches = PoliticalPromise.query.filter_by(is_duplicate_speech=True).count()
        videos = PromiseSource.query.filter_by(source_type="video_transcript").count()
        failed_jobs = PromiseResearchJob.query.filter_by(status="failed").count()
        politicians_analyzed = db.session.query(PoliticalPromise.politician_id).distinct().count()

        return jsonify(
            {
                "total_promises": total_promises,
                "politicians_analyzed": politicians_analyzed,
                "total_sources": PromiseSource.query.count(),
                "videos_processed": videos,
                "verified_promises": verified,
                "unverified_promises": unverified,
                "repeated_themes": PromiseTheme.query.count(),
                "duplicate_sources": dup_speeches,
                "failed_jobs": failed_jobs,
            }
        )

    @app.get("/api/admin/promises")
    @require_admin
    def admin_list_promises():
        politician_id = request.args.get("politician_id", type=int)
        status = (request.args.get("verification_status") or "").strip()
        q = PoliticalPromise.query
        if politician_id:
            q = q.filter_by(politician_id=politician_id)
        if status:
            q = q.filter_by(verification_status=status)
        items = q.order_by(PoliticalPromise.created_at.desc()).limit(100).all()
        return jsonify({"promises": [p.to_dict() for p in items]})

    @app.post("/api/admin/promises/research")
    @require_admin
    def admin_start_promise_research():
        data = request.get_json(silent=True) or {}
        scope = data.get("scope", "politician")
        target_id = data.get("target_id")
        async_exec = bool(data.get("async", False))
        label = data.get("target_label") or f"{scope}:{target_id or 'all'}"
        job = enqueue_promise_research(
            app,
            job_scope=scope,
            target_id=int(target_id) if target_id else None,
            target_label=label,
            async_exec=async_exec,
        )
        log_audit("promise_research", "promise_research_job", job.id, f"Started {scope} research: {label}")
        db.session.commit()
        return jsonify({"job": job.to_dict()}), 202

    @app.post("/api/admin/promises/ingest-url")
    @require_admin
    def admin_ingest_promise_source():
        if "file" in request.files:
            file = request.files["file"]
            cand_id = request.form.get("politician_id", type=int)
            cand = db.session.get(Candidate, cand_id) if cand_id else None
            summary = ingest_url_or_text_for_promises(
                cand=cand,
                source_url=request.form.get("source_url") or "https://www.eci.gov.in/",
                source_name=request.form.get("source_name") or file.filename or "Manifesto PDF",
                source_type="manifesto",
                promise_type=request.form.get("promise_type") or "party_manifesto",
                publication_date=request.form.get("publication_date"),
                pdf_bytes=file.read(),
            )
            log_audit("ingest_promise_pdf", "political_promise", cand_id, str(summary))
            db.session.commit()
            return jsonify({"summary": summary}), 201

        data = request.get_json(silent=True) or {}
        cand_id = data.get("politician_id")
        cand = db.session.get(Candidate, int(cand_id)) if cand_id else None
        summary = ingest_url_or_text_for_promises(
            cand=cand,
            source_url=data.get("source_url") or "",
            source_name=data.get("source_name") or "Public Speech / Article",
            source_type=data.get("source_type") or "news_article",
            raw_text=data.get("raw_text"),
            promise_type=data.get("promise_type") or "candidate",
            publication_date=data.get("publication_date"),
            timestamp_in_video=data.get("timestamp_in_video"),
        )
        log_audit("ingest_promise_source", "political_promise", cand.id if cand else None, str(summary))
        db.session.commit()
        return jsonify({"summary": summary}), 201

    @app.put("/api/admin/promises/<int:promise_id>")
    @require_admin
    def admin_update_promise(promise_id: int):
        p = db.session.get(PoliticalPromise, promise_id)
        if not p:
            return jsonify({"error": "Promise not found"}), 404
        data = request.get_json(silent=True) or {}
        for field in (
            "politician_id",
            "promise_category",
            "promise_type",
            "verification_status",
            "fulfillment_status",
            "authority_responsible",
            "expected_timeframe",
            "outcome_evidence",
        ):
            if field in data:
                setattr(p, field, data[field])
        p.status_updated_at = db.func.now()
        db.session.commit()
        if p.politician_id:
            recompute_aggregations_for_politician(p.politician_id)
        log_audit("update_promise", "political_promise", p.id, f"Updated promise #{p.id}")
        db.session.commit()
        return jsonify({"promise": p.to_dict()})

    @app.post("/api/admin/promises/themes/merge")
    @require_admin
    def admin_merge_promise_themes():
        data = request.get_json(silent=True) or {}
        primary_id = data.get("primary_id")
        duplicate_id = data.get("duplicate_id")
        if not primary_id or not duplicate_id or primary_id == duplicate_id:
            return jsonify({"error": "Valid primary_id and duplicate_id required"}), 400
        primary = db.session.get(PromiseTheme, int(primary_id))
        dup = db.session.get(PromiseTheme, int(duplicate_id))
        if not primary or not dup:
            return jsonify({"error": "Theme not found"}), 404

        PromiseThemeMatch.query.filter_by(theme_id=dup.id).update({"theme_id": primary.id})
        PromiseAggregation.query.filter_by(theme_id=dup.id).delete()
        db.session.delete(dup)
        db.session.commit()
        for pid in {p.politician_id for p in PoliticalPromise.query.all() if p.politician_id}:
            recompute_aggregations_for_politician(pid)
        log_audit("merge_promise_themes", "promise_theme", primary.id, f"Merged theme #{duplicate_id} into #{primary_id}")
        db.session.commit()
        return jsonify({"theme": primary.to_dict()})

    @app.get("/api/admin/promises/jobs")
    @require_admin
    def admin_list_promise_jobs():
        jobs = PromiseResearchJob.query.order_by(PromiseResearchJob.started_at.desc()).limit(30).all()
        return jsonify({"jobs": [j.to_dict() for j in jobs]})

    @app.post("/api/admin/promises/jobs/<int:job_id>/retry")
    @require_admin
    def admin_retry_promise_job(job_id: int):
        old_job = db.session.get(PromiseResearchJob, job_id)
        if not old_job:
            return jsonify({"error": "Research job not found"}), 404
        new_job = enqueue_promise_research(
            app, old_job.job_scope, old_job.target_id, old_job.target_label, async_exec=True
        )
        return jsonify({"job": new_job.to_dict()}), 202

    @app.get("/api/admin/promises/export")
    @require_admin
    def admin_export_promises():
        fmt = request.args.get("format", "json").lower()
        items = PoliticalPromise.query.order_by(PoliticalPromise.id.asc()).all()
        if fmt == "csv":
            buf = io.StringIO()
            writer = csv.writer(buf)
            writer.writerow(
                [
                    "id",
                    "politician_id",
                    "promise_category",
                    "promise_type",
                    "promise_text",
                    "numerical_commitment",
                    "promise_date",
                    "verification_status",
                    "fulfillment_status",
                    "source_url",
                ]
            )
            for p in items:
                writer.writerow(
                    [
                        p.id,
                        p.politician_id,
                        p.promise_category,
                        p.promise_type,
                        p.promise_text,
                        p.numerical_commitment or "",
                        p.promise_date or "",
                        p.verification_status,
                        p.fulfillment_status,
                        p.sources[0].source_url if p.sources else "",
                    ]
                )
            return Response(
                buf.getvalue(),
                mimetype="text/csv",
                headers={"Content-Disposition": "attachment; filename=political_promises.csv"},
            )
        return jsonify({"promises": [p.to_dict() for p in items]})

    # ── Complete India Political Database & Coverage APIs ───────────────────
    @app.get("/api/coverage")
    def get_database_coverage():
        return jsonify(compute_database_coverage_stats())

    @app.get("/api/states")
    def list_states_ut():
        states = StateUT.query.order_by(StateUT.state_type.asc(), StateUT.name.asc()).all()
        cov_by_name = {g.state_name: g.to_dict() for g in GeographicCoverage.query.all()}
        out = []
        for st in states:
            item = st.to_dict()
            item["coverage"] = cov_by_name.get(st.name)
            out.append(item)
        return jsonify({"states": out, "total": len(out)})

    @app.post("/api/admin/sources/discover")
    @require_admin
    def admin_discover_sources():
        stats = discover_online_sources()
        log_audit("discover_sources", "source_registry", None, f"Discovered {stats['discovered']} repos")
        db.session.commit()
        return jsonify({"discovery": stats, "sources": [s.to_dict() for s in SourceRegistry.query.all()]})

    @app.post("/api/admin/bulk-ingest")
    @require_admin
    def admin_bulk_ingest():
        data = request.get_json(silent=True) or {}
        source_codes = data.get("source_codes") or [
            "in_rolls_ge_2024",
            "in_rolls_ae_2023_2026",
            "tcpd_rajya_sabha",
            "datameet_myneta_affidavits",
            "wikidata_india",
        ]
        jobs = []
        for code in source_codes:
            src = SourceRegistry.query.filter_by(code=code).first()
            if src:
                job = enqueue_sync_job(app, source_code=code, trigger_type="bulk_api", async_exec=True)
                jobs.append(job.to_dict())
        log_audit("trigger_bulk_ingest", "data_sync_job", None, f"Queued {len(jobs)} bulk ingestion jobs")
        db.session.commit()
        return jsonify({"jobs": jobs}), 202

    @app.get("/api/admin/conflicts")
    @require_admin
    def admin_list_conflicts():
        status = (request.args.get("status") or "").strip()
        page = max(1, request.args.get("page", default=1, type=int))
        per_page = min(100, max(1, request.args.get("per_page", default=25, type=int)))
        q = DataConflictReview.query.order_by(DataConflictReview.created_at.desc())
        if status:
            q = q.filter(DataConflictReview.status == status)
        total = q.count()
        items = q.offset((page - 1) * per_page).limit(per_page).all()
        return jsonify({"conflicts": [c.to_dict() for c in items], "total": total, "page": page})

    @app.put("/api/admin/conflicts/<int:conflict_id>")
    @require_admin
    def admin_resolve_conflict(conflict_id: int):
        conflict = db.session.get(DataConflictReview, conflict_id)
        if not conflict:
            return jsonify({"error": "Conflict record not found"}), 404
        data = request.get_json(silent=True) or {}
        new_status = data.get("status", "resolved")
        if new_status not in {"open", "resolved", "dismissed"}:
            return jsonify({"error": "Invalid status"}), 400
        conflict.status = new_status
        log_audit("resolve_conflict", "data_conflict_review", conflict.id, f"Marked conflict #{conflict.id} as {new_status}")
        db.session.commit()
        return jsonify({"conflict": conflict.to_dict()})

    # ── Netra AI Conversational RAG Research Routes ────────────────────────
    @app.get("/api/brand")
    def get_brand_config():
        return jsonify(app.config["BRANDING"])

    @app.get("/api/chat/suggestions")
    def netra_chat_suggestions():
        candidate_id = request.args.get("candidate_id", type=int)
        lang = request.args.get("lang", "en").strip().lower()
        if lang not in {"en", "hi", "bn"}:
            lang = "en"
        cand = db.session.get(Candidate, candidate_id) if candidate_id else None
        return jsonify(
            {
                "primary_candidate": cand.to_summary_dict() if cand else None,
                "language": lang,
                "suggested_questions": generate_suggested_questions(cand, lang),
            }
        )

    @app.post("/api/chat/message")
    def netra_chat_message():
        data = request.get_json(silent=True) or {}
        client_id = request.headers.get("X-Forwarded-For", request.remote_addr or "local").split(",")[0].strip()
        session_tok = (data.get("session_token") or "").strip() or None
        rate_key = f"{client_id}:{session_tok or 'anon'}"
        allowed, retry_after = check_rate_limit(
            rate_key, max_per_min=app.config.get("CHAT_RATE_LIMIT_PER_MIN", 25)
        )
        if not allowed:
            return (
                jsonify(
                    {
                        "error": f"Rate limit exceeded for Netra AI. Please wait {retry_after}s before asking another research question.",
                        "retry_after": retry_after,
                    }
                ),
                429,
                {"Retry-After": str(retry_after)},
            )

        query = data.get("query") or ""
        candidate_id = data.get("candidate_id")
        compare_ids = data.get("compare_candidate_ids") or []
        language = data.get("language")
        consent_to_store = bool(data.get("consent_to_store", False))

        try:
            result = run_netra_ai_research(
                query=query,
                candidate_id=int(candidate_id) if candidate_id else None,
                compare_candidate_ids=[int(x) for x in compare_ids if str(x).isdigit()],
                language=language,
                session_token=session_tok,
                consent_to_store=consent_to_store,
            )
            return jsonify(result)
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400

    @app.get("/api/chat/session/<session_token>")
    def netra_get_chat_session(session_token: str):
        sess = ChatSession.query.filter_by(session_token=session_token).first()
        if not sess:
            return jsonify({"session": None, "messages": []})
        return jsonify(
            {
                "session": sess.to_dict(),
                "messages": [m.to_dict() for m in sess.messages],
            }
        )

    @app.delete("/api/chat/session/<session_token>")
    def netra_clear_chat_session(session_token: str):
        sess = ChatSession.query.filter_by(session_token=session_token).first()
        if sess:
            db.session.delete(sess)
            db.session.commit()
        return jsonify({"cleared": True})

    @app.get("/api/chat/source-inspect")
    def netra_source_inspect():
        url = (request.args.get("url") or "").strip()
        candidate_id = request.args.get("candidate_id", type=int)
        if not url:
            return jsonify({"error": "Missing source URL"}), 400
        return jsonify(inspect_source_details(url, candidate_id=candidate_id))

    return app


app = create_app()

if __name__ == "__main__":
    app.run(
        host="0.0.0.0",
        port=int(os.getenv("PORT", "5000")),
        debug=os.getenv("FLASK_DEBUG", "true").lower() == "true",
        use_reloader=False,
    )
