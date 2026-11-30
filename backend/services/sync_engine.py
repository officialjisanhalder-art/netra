import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from typing import Any
import requests

from models import (
    db,
    Party,
    Constituency,
    Election,
    Candidate,
    CandidateElectionRecord,
    CandidateAffidavit,
    CandidateAsset,
    CandidateLiability,
    CandidateCriminalCase,
    CandidateEducation,
    Source,
    SourceDocument,
    SourceRegistry,
    DataSyncJob,
    DataChangeHistory,
)
from services.document_extractor import (
    compute_sha256,
    normalize_name,
    normalize_party,
    parse_csv_candidates,
    parse_json_candidates,
)
from services.source_registry import check_source_health

_EXECUTOR = ThreadPoolExecutor(max_workers=2)


def _get_or_create_party(party_str: str) -> Party:
    name, abbr = normalize_party(party_str)
    party = Party.query.filter(
        (Party.party_name.ilike(name)) | (Party.party_abbreviation.ilike(abbr))
    ).first()
    if not party:
        party = Party(party_name=name, party_abbreviation=abbr)
        db.session.add(party)
        db.session.flush()
    return party


def _get_or_create_constituency(name: str, state: str, ctype: str = "Lok Sabha") -> Constituency:
    clean_name = normalize_name(name)
    clean_state = normalize_name(state)
    c = Constituency.query.filter(
        Constituency.constituency_name.ilike(clean_name),
        Constituency.state.ilike(clean_state),
    ).first()
    if not c:
        c = Constituency(
            constituency_name=clean_name,
            state=clean_state,
            constituency_type=ctype,
        )
        db.session.add(c)
        db.session.flush()
    return c


def _get_or_create_election(election_type: str, year: int, state: str, constituency: Constituency) -> Election:
    el = Election.query.filter_by(
        election_type=election_type,
        election_year=year,
        constituency_id=constituency.id,
    ).first()
    if not el:
        el = Election(
            election_type=election_type,
            election_year=year,
            state=state,
            constituency_id=constituency.id,
        )
        db.session.add(el)
        db.session.flush()
    return el


def ingest_candidate_records(
    records: list[dict[str, Any]],
    source_name: str,
    source_url: str,
    source_type: str = "secondary_public",
    content_hash: str | None = None,
    document_type: str = "json",
    actor: str = "sync_engine",
) -> dict[str, int]:
    """
    Ingest normalized candidate records into PostgreSQL/SQLite.
    - Deduplicates unchanged documents via SHA-256 hash.
    - Preserves historical election records without overwriting past elections.
    - Logs changes to DataChangeHistory.
    """
    if content_hash:
        existing_doc = SourceDocument.query.filter_by(
            content_hash=content_hash, document_url=source_url
        ).first()
        if existing_doc:
            existing_doc.date_last_verified = datetime.now(timezone.utc)
            db.session.commit()
            return {"discovered": len(records), "created": 0, "updated": 0, "skipped": len(records)}

    created = 0
    updated = 0
    skipped = 0

    for row in records:
        raw_name = row.get("full_name") or row.get("name") or row.get("candidate_name") or ""
        full_name = normalize_name(raw_name)
        state = normalize_name(row.get("state") or "Unknown")
        if not full_name:
            skipped += 1
            continue

        party_str = row.get("party") or row.get("party_name") or row.get("party_abbreviation") or "Independent"
        party = _get_or_create_party(party_str)

        const_name = row.get("constituency") or row.get("constituency_name")
        election_type = row.get("election_type") or "Lok Sabha"
        constituency = (
            _get_or_create_constituency(const_name, state, election_type) if const_name else None
        )

        # Match existing candidate by name + state (stable person identity)
        cand = Candidate.query.filter(
            Candidate.full_name.ilike(full_name),
            Candidate.state.ilike(state),
        ).first()

        is_new = cand is None
        if is_new:
            cand = Candidate(
                full_name=full_name,
                aliases=row.get("aliases"),
                party_id=party.id,
                constituency_id=constituency.id if constituency else None,
                state=state,
                candidate_type=row.get("candidate_type") or "Candidate",
                biography=row.get("biography"),
                verification_status=source_type,
            )
            db.session.add(cand)
            db.session.flush()
            created += 1
            db.session.add(
                DataChangeHistory(
                    candidate_id=cand.id,
                    table_name="candidates",
                    record_id=cand.id,
                    change_type="insert",
                    field_name="full_name",
                    new_value=full_name,
                    source_url=source_url,
                    changed_by=actor,
                )
            )
        else:
            changed = False
            if party and cand.party_id != party.id:
                db.session.add(
                    DataChangeHistory(
                        candidate_id=cand.id,
                        table_name="candidates",
                        record_id=cand.id,
                        change_type="update",
                        field_name="party_id",
                        old_value=str(cand.party_id),
                        new_value=str(party.id),
                        source_url=source_url,
                        changed_by=actor,
                    )
                )
                cand.party_id = party.id
                changed = True
            if constituency and cand.constituency_id != constituency.id:
                cand.constituency_id = constituency.id
                changed = True
            if changed:
                updated += 1
            else:
                skipped += 1

        # Historical election record (preserved per election year)
        year_val = row.get("election_year")
        if year_val and constituency:
            yr = int(year_val)
            el = _get_or_create_election(election_type, yr, state, constituency)
            existing_er = CandidateElectionRecord.query.filter_by(
                candidate_id=cand.id, election_id=el.id
            ).first()
            if not existing_er:
                db.session.add(
                    CandidateElectionRecord(
                        candidate_id=cand.id,
                        election_id=el.id,
                        party_id=party.id,
                        election_result=row.get("election_result") or "Contested",
                        vote_count=int(row["vote_count"]) if row.get("vote_count") else None,
                        vote_percentage=float(row["vote_percentage"]) if row.get("vote_percentage") else None,
                    )
                )

        # Affidavit + normalized education/assets/liabilities/criminal cases
        if any(row.get(k) for k in ("education", "profession", "declared_assets", "declared_liabilities")):
            decl_yr = int(row.get("declaration_year") or row.get("election_year") or 2024)
            existing_aff = CandidateAffidavit.query.filter_by(
                candidate_id=cand.id, declaration_year=decl_yr
            ).first()
            if not existing_aff:
                aff = CandidateAffidavit(
                    candidate_id=cand.id,
                    declaration_year=decl_yr,
                    education=row.get("education"),
                    education_institution=row.get("education_institution"),
                    profession=row.get("profession"),
                    movable_assets=row.get("movable_assets"),
                    immovable_assets=row.get("immovable_assets"),
                    declared_assets=row.get("declared_assets"),
                    declared_liabilities=row.get("declared_liabilities"),
                    declared_criminal_cases=row.get("declared_criminal_cases") or [],
                    source_url=source_url,
                    verification_status=source_type,
                )
                db.session.add(aff)
                db.session.flush()

                if row.get("education"):
                    db.session.add(
                        CandidateEducation(
                            candidate_id=cand.id,
                            affidavit_id=aff.id,
                            qualification=row["education"],
                            institution=row.get("education_institution"),
                            source_url=source_url,
                        )
                    )
                if row.get("declared_assets"):
                    db.session.add(
                        CandidateAsset(
                            candidate_id=cand.id,
                            affidavit_id=aff.id,
                            declaration_year=decl_yr,
                            asset_type="total",
                            amount_display=row["declared_assets"],
                            source_url=source_url,
                        )
                    )
                if row.get("declared_liabilities"):
                    db.session.add(
                        CandidateLiability(
                            candidate_id=cand.id,
                            affidavit_id=aff.id,
                            declaration_year=decl_yr,
                            amount_display=row["declared_liabilities"],
                            source_url=source_url,
                        )
                    )

        # Source provenance
        existing_src = Source.query.filter_by(candidate_id=cand.id, source_url=source_url).first()
        if not existing_src:
            db.session.add(
                Source(
                    candidate_id=cand.id,
                    source_name=source_name,
                    source_url=source_url,
                    source_type=source_type,
                    publication_year=int(year_val) if year_val else None,
                    extraction_confidence=0.95,
                    data_version=1,
                )
            )

    if content_hash:
        db.session.add(
            SourceDocument(
                document_title=source_name,
                document_url=source_url,
                document_type=document_type,
                content_hash=content_hash,
                verification_status=source_type,
                extraction_confidence=0.95,
            )
        )

    db.session.commit()
    return {
        "discovered": len(records),
        "created": created,
        "updated": updated,
        "skipped": skipped,
    }


def run_sync_job(app, job_id: int, dataset_url: str | None = None):
    """Execute a DataSyncJob with exponential backoff retry & rate limiting."""
    with app.app_context():
        job = db.session.get(DataSyncJob, job_id)
        if not job:
            return

        job.status = "running"
        db.session.commit()

        source = SourceRegistry.query.filter_by(code=job.source_code).first()
        max_retries = 2

        for attempt in range(max_retries + 1):
            try:
                if source:
                    check_source_health(source)
                    if not source.enabled and not dataset_url:
                        job.status = "completed"
                        job.error_message = (
                            f"Source '{source.name}' is in '{source.access_method}' mode. "
                            "Health check completed; enable an authorized feed or provide a dataset URL to ingest."
                        )
                        job.completed_at = datetime.now(timezone.utc)
                        db.session.commit()
                        return

                if source and not dataset_url:
                    from services.india_bulk_ingestor import (
                        ingest_myneta_affidavit_csv,
                        ingest_rajya_sabha_csv,
                        ingest_tcpd_dataset,
                        ingest_wikidata_executives_and_legislators,
                        recompute_geographic_coverage,
                    )

                    if source.code == "in_rolls_ge_2024":
                        s1 = ingest_tcpd_dataset(
                            "https://raw.githubusercontent.com/in-rolls/eci_results/main/data/release/GE_2024.csv.gz",
                            source.name,
                            default_election_type="Lok Sabha",
                            source_code="in_rolls_ge_2024",
                        )
                        s2 = ingest_tcpd_dataset(
                            "https://raw.githubusercontent.com/in-rolls/eci_results/main/data/release/GE_byelections_2022_2026.csv.gz",
                            "ECI Lok Sabha By-Elections 2022-2026 (in-rolls)",
                            default_election_type="Lok Sabha By-Election",
                            source_code="in_rolls_ge_2024",
                        )
                        job.items_discovered = s1["discovered"] + s2["discovered"]
                        job.items_created = s1["created"] + s2["created"]
                        job.items_updated = s1["updated"] + s2["updated"]
                        job.items_skipped = s1["skipped"] + s2["skipped"]
                    elif source.code == "in_rolls_ae_2023_2026":
                        s1 = ingest_tcpd_dataset(
                            "https://raw.githubusercontent.com/in-rolls/eci_results/main/data/release/AE_2023_2026.csv.gz",
                            source.name,
                            default_election_type="Vidhan Sabha",
                            source_code="in_rolls_ae_2023_2026",
                        )
                        s2 = ingest_tcpd_dataset(
                            "https://raw.githubusercontent.com/in-rolls/eci_results/main/data/release/AE_byelections_2022_2026.csv.gz",
                            "ECI State Assembly By-Elections 2022-2026 (in-rolls)",
                            default_election_type="Vidhan Sabha By-Election",
                            source_code="in_rolls_ae_2023_2026",
                        )
                        job.items_discovered = s1["discovered"] + s2["discovered"]
                        job.items_created = s1["created"] + s2["created"]
                        job.items_updated = s1["updated"] + s2["updated"]
                        job.items_skipped = s1["skipped"] + s2["skipped"]
                    elif source.code == "tcpd_ge_all_states":
                        summary = ingest_tcpd_dataset(
                            source.base_url,
                            source.name,
                            default_election_type="Lok Sabha",
                            source_code="tcpd_ge_all_states",
                        )
                        job.items_discovered = summary["discovered"]
                        job.items_created = summary["created"]
                        job.items_updated = summary["updated"]
                        job.items_skipped = summary["skipped"]
                    elif source.code == "tcpd_ae_all_states":
                        summary = ingest_tcpd_dataset(
                            source.base_url,
                            source.name,
                            default_election_type="Vidhan Sabha",
                            source_code="tcpd_ae_all_states",
                        )
                        job.items_discovered = summary["discovered"]
                        job.items_created = summary["created"]
                        job.items_updated = summary["updated"]
                        job.items_skipped = summary["skipped"]
                    elif source.code == "tcpd_rajya_sabha":
                        summary = ingest_rajya_sabha_csv(source.base_url, source.name)
                        job.items_discovered = summary["discovered"]
                        job.items_created = summary["created"]
                        job.items_updated = summary["updated"]
                        job.items_skipped = summary["skipped"]
                    elif source.code == "datameet_myneta_affidavits":
                        tot = {"discovered": 0, "created": 0, "updated": 0, "skipped": 0}
                        for yr, fname in [
                            (2014, "myneta.2014.csv"),
                            (2009, "myneta.2009.csv"),
                            (2004, "myneta.2004.csv"),
                        ]:
                            s = ingest_myneta_affidavit_csv(
                                f"https://raw.githubusercontent.com/datameet/india-election-data/master/affidavits/{fname}",
                                yr,
                                f"DataMeet MyNeta Affidavits {yr}",
                            )
                            for k in tot:
                                tot[k] += s[k]
                        job.items_discovered = tot["discovered"]
                        job.items_created = tot["created"]
                        job.items_updated = tot["updated"]
                        job.items_skipped = tot["skipped"]
                    elif source.code == "wikidata_india":
                        from services.live_fetcher import fetch_and_ingest_indian_politician

                        summary = ingest_wikidata_executives_and_legislators(limit=1500)
                        starter_queries = [
                            "Narendra Modi",
                            "Rahul Gandhi",
                            "Mamata Banerjee",
                            "Amit Shah",
                            "Arvind Kejriwal",
                            "Shashi Tharoor",
                            "Yogi Adityanath",
                            "M. K. Stalin",
                        ]
                        created_count = summary["created"]
                        for q_name in starter_queries:
                            res_list = fetch_and_ingest_indian_politician(q_name, force=True)
                            created_count += len(res_list)
                        job.items_discovered = summary["discovered"] + len(starter_queries)
                        job.items_created = created_count
                        job.items_updated = summary["updated"]
                        job.items_skipped = summary["skipped"]
                    recompute_geographic_coverage()

                if dataset_url:
                    resp = requests.get(
                        dataset_url,
                        headers={"User-Agent": "NETRA-CivicBot/1.0"},
                        timeout=10,
                    )
                    resp.raise_for_status()
                    c_hash = compute_sha256(resp.content)
                    ctype = resp.headers.get("Content-Type", "").lower()
                    if "json" in ctype or dataset_url.lower().endswith(".json"):
                        records = parse_json_candidates(resp.text)
                        doc_type = "json"
                    else:
                        records = parse_csv_candidates(resp.text)
                        doc_type = "csv"

                    summary = ingest_candidate_records(
                        records=records,
                        source_name=source.name if source else job.source_code,
                        source_url=dataset_url,
                        source_type="verified_official" if (source and source.source_tier == "primary_official") else "secondary_public",
                        content_hash=c_hash,
                        document_type=doc_type,
                        actor=f"sync_job:{job.id}",
                    )
                    job.items_discovered = summary["discovered"]
                    job.items_created = summary["created"]
                    job.items_updated = summary["updated"]
                    job.items_skipped = summary["skipped"]

                if source:
                    source.last_synced_at = datetime.now(timezone.utc)
                job.status = "completed"
                job.completed_at = datetime.now(timezone.utc)
                db.session.commit()
                return
            except Exception as exc:
                job.retry_count = attempt + 1
                job.error_message = str(exc)
                db.session.commit()
                if attempt < max_retries:
                    time.sleep(2 ** attempt)

        job.status = "failed"
        job.completed_at = datetime.now(timezone.utc)
        db.session.commit()


def enqueue_sync_job(app, source_code: str, trigger_type: str = "manual", dataset_url: str | None = None, async_exec: bool = True) -> DataSyncJob:
    job = DataSyncJob(source_code=source_code, trigger_type=trigger_type, status="queued")
    db.session.add(job)
    db.session.commit()
    if async_exec:
        _EXECUTOR.submit(run_sync_job, app, job.id, dataset_url)
    else:
        run_sync_job(app, job.id, dataset_url)
    return job
