import csv
import gzip
import io
import re
from datetime import datetime, timezone
from typing import Any
import requests
from sqlalchemy import func

from models import (
    db,
    StateUT,
    Party,
    Constituency,
    Election,
    Candidate,
    PoliticianAlias,
    CandidateElectionRecord,
    CandidateAffidavit,
    CandidateEducation,
    CandidateAsset,
    CandidateLiability,
    CandidateCriminalCase,
    ParliamentMember,
    StateAssemblyMember,
    Minister,
    PoliticalOffice,
    Source,
    SourceDocument,
    SourceRegistry,
    DataSyncJob,
    GeographicCoverage,
    DataConflictReview,
)
from services.document_extractor import compute_sha256, normalize_name, normalize_party

HEADERS = {"User-Agent": "NETRA-IndiaIngestor/1.0 (+civic-transparency)"}

STATES_28 = [
    "Andhra Pradesh", "Arunachal Pradesh", "Assam", "Bihar", "Chhattisgarh", "Goa",
    "Gujarat", "Haryana", "Himachal Pradesh", "Jharkhand", "Karnataka", "Kerala",
    "Madhya Pradesh", "Maharashtra", "Manipur", "Meghalaya", "Mizoram", "Nagaland",
    "Odisha", "Punjab", "Rajasthan", "Sikkim", "Tamil Nadu", "Telangana",
    "Tripura", "Uttar Pradesh", "Uttarakhand", "West Bengal",
]

UTS_8 = [
    "Andaman and Nicobar Islands",
    "Chandigarh",
    "Dadra and Nagar Haveli and Daman and Diu",
    "Delhi",
    "Jammu and Kashmir",
    "Ladakh",
    "Lakshadweep",
    "Puducherry",
]

STATE_ALIAS_MAP = {
    "andaman & nicobar islands": "Andaman and Nicobar Islands",
    "andaman and nicobar islands": "Andaman and Nicobar Islands",
    "dadra & nagar haveli": "Dadra and Nagar Haveli and Daman and Diu",
    "dadra & nagar haveli & daman & diu": "Dadra and Nagar Haveli and Daman and Diu",
    "daman & diu": "Dadra and Nagar Haveli and Daman and Diu",
    "nct of delhi": "Delhi",
    "delhi & ncr": "Delhi",
    "delhi": "Delhi",
    "jammu & kashmir": "Jammu and Kashmir",
    "jammu and kashmir": "Jammu and Kashmir",
    "orissa": "Odisha",
    "uttaranchal": "Uttarakhand",
    "pondicherry": "Puducherry",
    "puducherry": "Puducherry",
    "madras": "Tamil Nadu",
    "mysore": "Karnataka",
    "goa, daman & diu": "Goa",
    "goa daman & diu": "Goa",
    "bombay": "Maharashtra",
    "nominated": "Nominated",
}

ST_CODE_MAP = {
    "S01": "Andhra Pradesh", "S02": "Arunachal Pradesh", "S03": "Assam", "S04": "Bihar",
    "S05": "Goa", "S06": "Gujarat", "S07": "Haryana", "S08": "Himachal Pradesh",
    "S09": "Jammu and Kashmir", "S10": "Karnataka", "S11": "Kerala", "S12": "Madhya Pradesh",
    "S13": "Maharashtra", "S14": "Manipur", "S15": "Meghalaya", "S16": "Mizoram",
    "S17": "Nagaland", "S18": "Odisha", "S19": "Punjab", "S20": "Rajasthan",
    "S21": "Sikkim", "S22": "Tamil Nadu", "S23": "Tripura", "S24": "Uttar Pradesh",
    "S25": "West Bengal", "S26": "Chhattisgarh", "S27": "Jharkhand", "S28": "Uttarakhand",
    "S29": "Telangana", "U01": "Andaman and Nicobar Islands", "U02": "Chandigarh",
    "U03": "Dadra and Nagar Haveli and Daman and Diu", "U04": "Dadra and Nagar Haveli and Daman and Diu",
    "U05": "Delhi", "U06": "Lakshadweep", "U07": "Puducherry", "U08": "Ladakh",
}


def canonicalize_state(raw: str) -> str:
    cleaned = re.sub(r"\s+", " ", (raw or "").replace("_", " ").strip())
    if not cleaned:
        return "India"
    lower = cleaned.lower()
    if lower in STATE_ALIAS_MAP:
        return STATE_ALIAS_MAP[lower]
    for s in STATES_28 + UTS_8:
        if s.lower() == lower:
            return s
    return normalize_name(cleaned)


def ensure_states_seeded():
    existing = {s.name for s in StateUT.query.all()}
    for st in STATES_28:
        if st not in existing:
            db.session.add(StateUT(name=st, state_type="State"))
    for ut in UTS_8:
        if ut not in existing:
            db.session.add(StateUT(name=ut, state_type="Union Territory"))
    db.session.commit()


def _load_caches() -> dict[str, Any]:
    parties: dict[str, Party] = {}
    used_abbrs: set[str] = set()
    for p in Party.query.all():
        parties[p.party_abbreviation.upper()] = p
        parties[p.party_name.lower()] = p
        used_abbrs.add(p.party_abbreviation.upper())

    constituencies = {}
    for c in Constituency.query.all():
        constituencies[(c.constituency_name.lower(), c.state.lower(), c.constituency_type)] = c
        constituencies[(c.constituency_name.lower(), c.state.lower())] = c

    elections = {}
    for e in Election.query.all():
        elections[(e.election_type, e.election_year, e.constituency_id)] = e

    cand_by_pid = {}
    cand_by_name_state = {}
    ambiguous_name_states = set()
    for c in Candidate.query.all():
        if c.external_pid:
            cand_by_pid[c.external_pid] = c
        key = (c.full_name.lower(), c.state.lower())
        if key in cand_by_name_state and cand_by_name_state[key].id != c.id:
            ambiguous_name_states.add(key)
        else:
            cand_by_name_state[key] = c

    existing_ers = set(
        db.session.query(
            CandidateElectionRecord.candidate_id,
            CandidateElectionRecord.election_id,
        ).all()
    )

    return {
        "parties": parties,
        "used_abbrs": used_abbrs,
        "constituencies": constituencies,
        "elections": elections,
        "cand_by_pid": cand_by_pid,
        "cand_by_name_state": cand_by_name_state,
        "ambiguous_name_states": ambiguous_name_states,
        "existing_ers": existing_ers,
    }


def _get_or_create_party_cached(caches: dict[str, Any], party_raw: str) -> Party:
    raw_clean = (party_raw or "IND").strip() or "IND"
    hit = caches["parties"].get(raw_clean.upper()) or caches["parties"].get(raw_clean.lower())
    if hit:
        return hit

    p_name, p_abbr = normalize_party(raw_clean)
    safe_name = p_name[:155].strip() or "Independent"
    safe_abbr = p_abbr[:30].strip().upper() or "IND"

    hit = caches["parties"].get(safe_name.lower()) or caches["parties"].get(safe_abbr)
    if hit:
        caches["parties"][raw_clean.upper()] = hit
        caches["parties"][raw_clean.lower()] = hit
        return hit

    existing = Party.query.filter(Party.party_name.ilike(safe_name)).first()
    if existing:
        caches["parties"][safe_name.lower()] = existing
        caches["parties"][existing.party_abbreviation.upper()] = existing
        caches["parties"][raw_clean.upper()] = existing
        caches["parties"][raw_clean.lower()] = existing
        return existing

    # Ensure abbreviation uniqueness if two minor parties generate identical fallback abbr
    abbr_candidate = safe_abbr
    suffix = 2
    while abbr_candidate in caches["used_abbrs"] or Party.query.filter_by(party_abbreviation=abbr_candidate).first():
        abbr_candidate = f"{safe_abbr[:24]}-{suffix}"
        suffix += 1

    party_obj = Party(party_name=safe_name, party_abbreviation=abbr_candidate)
    db.session.add(party_obj)
    db.session.flush()
    caches["used_abbrs"].add(abbr_candidate)
    caches["parties"][safe_name.lower()] = party_obj
    caches["parties"][abbr_candidate] = party_obj
    caches["parties"][raw_clean.upper()] = party_obj
    caches["parties"][raw_clean.lower()] = party_obj
    return party_obj


def _safe_int(val: Any) -> int | None:
    if val is None or val == "" or str(val).lower() == "nan":
        return None
    try:
        return int(float(str(val).replace(",", "").strip()))
    except (ValueError, TypeError):
        return None


def _safe_float(val: Any) -> float | None:
    if val is None or val == "" or str(val).lower() == "nan":
        return None
    try:
        return float(str(val).replace(",", "").strip())
    except (ValueError, TypeError):
        return None


def _download_text_or_gz(url: str) -> tuple[str, str]:
    resp = requests.get(url, headers=HEADERS, timeout=60)
    resp.raise_for_status()
    raw = resp.content
    c_hash = compute_sha256(raw)
    if url.endswith(".gz") or raw[:2] == b"\x1f\x8b":
        text = gzip.decompress(raw).decode("utf-8", errors="replace")
    else:
        text = raw.decode("utf-8-sig", errors="replace")
    return text, c_hash


def ingest_tcpd_dataset(
    url: str,
    source_name: str,
    default_election_type: str = "Lok Sabha",
    source_code: str = "tcpd_archive",
    max_rows: int | None = None,
) -> dict[str, int]:
    """
    Fast bulk ingestion for TCPD Lok Dhaba & in-rolls ECI statistical CSV/CSV.GZ files.
    Resolves candidate identity by TCPD `pid` first, preserving one person profile across
    multiple historical elections, parties, and constituencies.
    """
    ensure_states_seeded()
    text, c_hash = _download_text_or_gz(url)

    existing_doc = SourceDocument.query.filter_by(content_hash=c_hash, document_url=url).first()
    if existing_doc:
        existing_doc.date_last_verified = datetime.now(timezone.utc)
        db.session.commit()
        return {"discovered": 0, "created": 0, "updated": 0, "skipped": 0, "records_added": 0}

    caches = _load_caches()
    reader = csv.DictReader(io.StringIO(text))
    sess = db.session()
    prev_expire = sess.expire_on_commit
    sess.expire_on_commit = False

    discovered = 0
    created = 0
    updated = 0
    records_added = 0
    skipped = 0

    pending_ers: list[CandidateElectionRecord] = []
    pending_parl: list[ParliamentMember] = []
    pending_mla: list[StateAssemblyMember] = []
    pending_sources: list[Source] = []
    seen_source_cands: set[int] = set()

    def flush_batches():
        if pending_ers:
            db.session.add_all(pending_ers)
            pending_ers.clear()
        if pending_parl:
            db.session.add_all(pending_parl)
            pending_parl.clear()
        if pending_mla:
            db.session.add_all(pending_mla)
            pending_mla.clear()
        if pending_sources:
            db.session.add_all(pending_sources)
            pending_sources.clear()
        db.session.commit()

    for row in reader:
        if max_rows and discovered >= max_rows:
            break
        discovered += 1

        cand_raw = (row.get("Candidate") or "").strip()
        if not cand_raw or cand_raw.upper() == "NOTA":
            skipped += 1
            continue

        cand_name = normalize_name(cand_raw)
        state = canonicalize_state(row.get("State_Name") or "")
        yr = _safe_int(row.get("Year"))
        if not yr:
            skipped += 1
            continue

        const_raw = normalize_name(row.get("Constituency_Name") or "Unknown")
        row_etype = (row.get("Election_Type") or "").strip().upper()
        if row_etype == "AE" or "AE" in default_election_type.upper() or "VIDHAN" in default_election_type.upper():
            el_type = "Vidhan Sabha"
        else:
            el_type = "Lok Sabha"

        # 1. Party
        p_raw = (row.get("Party") or "IND").strip()
        party_obj = _get_or_create_party_cached(caches, p_raw)

        # 2. Constituency
        c_key = (const_raw.lower(), state.lower(), el_type)
        const_obj = caches["constituencies"].get(c_key)
        if not const_obj:
            const_obj = Constituency(
                constituency_name=const_raw[:155],
                state=state[:95],
                constituency_type=el_type,
            )
            db.session.add(const_obj)
            db.session.flush()
            caches["constituencies"][c_key] = const_obj

        # 3. Election
        e_key = (el_type, yr, const_obj.id)
        el_obj = caches["elections"].get(e_key)
        if not el_obj:
            el_obj = Election(
                election_type=el_type,
                election_year=yr,
                state=state[:95],
                constituency_id=const_obj.id,
            )
            db.session.add(el_obj)
            db.session.flush()
            caches["elections"][e_key] = el_obj

        # 4. Candidate Identity Resolution (pid first, then unique name+state)
        pid = (row.get("pid") or "").strip() or None
        if pid and pid.lower() == "nan":
            pid = None

        pos = _safe_int(row.get("Position"))
        is_winner = pos == 1
        cand_obj = caches["cand_by_pid"].get(pid) if pid else None

        name_state_key = (cand_name.lower(), state.lower())
        if cand_obj is None and name_state_key not in caches["ambiguous_name_states"]:
            maybe_cand = caches["cand_by_name_state"].get(name_state_key)
            if maybe_cand:
                if pid and maybe_cand.external_pid and maybe_cand.external_pid != pid:
                    caches["ambiguous_name_states"].add(name_state_key)
                else:
                    cand_obj = maybe_cand

        if cand_obj is None:
            cand_type = "MP" if (is_winner and el_type == "Lok Sabha") else ("MLA" if (is_winner and el_type == "Vidhan Sabha") else "Candidate")
            role_cat = "elected_representative" if is_winner else "candidate"
            house_val = el_type if is_winner else None
            is_curr = bool(is_winner and ((el_type == "Lok Sabha" and yr >= 2024) or (el_type == "Vidhan Sabha" and yr >= 2021)))

            cand_obj = Candidate(
                full_name=cand_name[:175],
                external_pid=pid,
                gender=(row.get("Sex") or "").strip()[:15] or None,
                party_id=party_obj.id,
                constituency_id=const_obj.id,
                state=state[:95],
                candidate_type=cand_type,
                role_category=role_cat,
                house=house_val,
                is_current=is_curr,
                verification_status="secondary_public",
            )
            db.session.add(cand_obj)
            db.session.flush()
            created += 1
            if pid:
                caches["cand_by_pid"][pid] = cand_obj
            if name_state_key not in caches["cand_by_name_state"]:
                caches["cand_by_name_state"][name_state_key] = cand_obj
            else:
                caches["ambiguous_name_states"].add(name_state_key)
        else:
            # Update pid or upgrade elected role without erasing historical facts
            changed = False
            if pid and not cand_obj.external_pid:
                cand_obj.external_pid = pid
                caches["cand_by_pid"][pid] = cand_obj
                changed = True
            if is_winner:
                cand_obj.role_category = "elected_representative"
                if el_type == "Lok Sabha":
                    cand_obj.candidate_type = "MP"
                    cand_obj.house = "Lok Sabha"
                    if yr >= 2024:
                        cand_obj.is_current = True
                elif el_type == "Vidhan Sabha" and cand_obj.candidate_type != "MP":
                    cand_obj.candidate_type = "MLA"
                    cand_obj.house = "Vidhan Sabha"
                    if yr >= 2021:
                        cand_obj.is_current = True
                changed = True
            if cand_obj.full_name.lower() != cand_name.lower():
                existing_aliases = cand_obj.aliases or ""
                if cand_name not in existing_aliases:
                    cand_obj.aliases = f"{existing_aliases}, {cand_name}".strip(", ")
            if changed:
                updated += 1

        # 5. Historical Election Record
        er_key = (cand_obj.id, el_obj.id)
        if er_key not in caches["existing_ers"]:
            caches["existing_ers"].add(er_key)
            res_str = "Won" if pos == 1 else ("Runner-up" if pos == 2 else "Contested")
            pending_ers.append(
                CandidateElectionRecord(
                    candidate_id=cand_obj.id,
                    election_id=el_obj.id,
                    party_id=party_obj.id,
                    election_result=res_str,
                    position=pos,
                    vote_count=_safe_int(row.get("Votes")),
                    vote_percentage=_safe_float(row.get("Vote_Share_Percentage")),
                    margin=_safe_int(row.get("Margin")),
                    margin_percentage=_safe_float(row.get("Margin_Percentage")),
                    deposit_lost=(row.get("Deposit_Lost") or "").strip()[:15] or None,
                    source_url=url,
                )
            )
            records_added += 1

            if is_winner and el_type == "Lok Sabha":
                pending_parl.append(
                    ParliamentMember(
                        candidate_id=cand_obj.id,
                        house="Lok Sabha",
                        term_number=str(_safe_int(row.get("Assembly_No")) or ""),
                        constituency_or_state=const_raw[:155],
                        party_name=party_obj.party_name[:155],
                        is_nominated=False,
                        is_current=(yr >= 2024),
                        start_year=yr,
                        source_url=url,
                    )
                )
            elif is_winner and el_type == "Vidhan Sabha":
                pending_mla.append(
                    StateAssemblyMember(
                        candidate_id=cand_obj.id,
                        house="Vidhan Sabha",
                        state=state[:95],
                        constituency_name=const_raw[:155],
                        party_name=party_obj.party_name[:155],
                        is_current=(yr >= 2021),
                        term_year=yr,
                        source_url=url,
                    )
                )

        if cand_obj.id not in seen_source_cands and created > 0 and len(pending_sources) < 5000:
            seen_source_cands.add(cand_obj.id)
            pending_sources.append(
                Source(
                    candidate_id=cand_obj.id,
                    source_name=source_name,
                    source_url=url,
                    source_type="secondary_public",
                    publication_year=yr,
                    extraction_confidence=0.96,
                    data_version=1,
                )
            )

        if discovered % 4000 == 0:
            flush_batches()

    flush_batches()
    sess.expire_on_commit = prev_expire

    db.session.add(
        SourceDocument(
            document_title=source_name,
            document_url=url,
            document_type="csv.gz" if url.endswith(".gz") else "csv",
            content_hash=c_hash,
            verification_status="secondary_public",
            extraction_confidence=0.96,
        )
    )
    reg = SourceRegistry.query.filter_by(code=source_code).first()
    if reg:
        reg.last_synced_at = datetime.now(timezone.utc)
        reg.last_health_status = "healthy"
    db.session.commit()

    return {
        "discovered": discovered,
        "created": created,
        "updated": updated,
        "records_added": records_added,
        "skipped": skipped,
    }


def ingest_rajya_sabha_csv(url: str, source_name: str = "TCPD Rajya Sabha Members (1952–2022)") -> dict[str, int]:
    """Import elected & nominated Rajya Sabha MPs from TCPD open CSV."""
    ensure_states_seeded()
    text, c_hash = _download_text_or_gz(url)

    if SourceDocument.query.filter_by(content_hash=c_hash, document_url=url).first():
        return {"discovered": 0, "created": 0, "updated": 0, "skipped": 0}

    caches = _load_caches()
    reader = csv.DictReader(io.StringIO(text))
    discovered = created = updated = skipped = 0

    for row in reader:
        discovered += 1
        raw_name = (row.get("Member_Name") or "").strip()
        if not raw_name:
            skipped += 1
            continue
        name = normalize_name(re.sub(r"^(Shri|Smt\.?|Dr\.?|Prof\.?|Late)\s+", "", raw_name, flags=re.I))
        state = canonicalize_state(row.get("State") or "India")
        party_raw = (row.get("Party") or "IND").strip()
        party_obj = _get_or_create_party_cached(caches, party_raw)

        key = (name.lower(), state.lower())
        cand_obj = caches["cand_by_name_state"].get(key)
        is_nom = (row.get("Nominated") or "").strip().lower() in ("yes", "1", "true", "nominated")
        start_yr = _safe_int(row.get("Start_Date_Year"))
        end_yr = _safe_int(row.get("End_Date_Actual_Year"))
        is_curr = bool(end_yr is None or end_yr >= 2024)

        if not cand_obj:
            cand_obj = Candidate(
                full_name=name[:175],
                gender=(row.get("Gender") or "").strip()[:15] or None,
                party_id=party_obj.id,
                state=state[:95],
                candidate_type="MP",
                role_category="elected_representative",
                house="Rajya Sabha",
                is_current=is_curr,
                previous_offices=(row.get("Positions_Held") or "")[:400] or None,
                verification_status="secondary_public",
            )
            db.session.add(cand_obj)
            db.session.flush()
            caches["cand_by_name_state"][key] = cand_obj
            created += 1
        else:
            cand_obj.role_category = "elected_representative"
            if not cand_obj.house:
                cand_obj.house = "Rajya Sabha"
            updated += 1

        db.session.add(
            ParliamentMember(
                candidate_id=cand_obj.id,
                house="Rajya Sabha",
                term_number=str(_safe_int(row.get("Term_No")) or ""),
                constituency_or_state=state[:155],
                party_name=p_name[:155],
                is_nominated=is_nom,
                is_current=is_curr,
                start_year=start_yr,
                end_year=end_yr,
                source_url=url,
            )
        )
        edu = (row.get("Educational_Qualification") or "").strip()
        if edu:
            db.session.add(
                CandidateEducation(
                    candidate_id=cand_obj.id,
                    qualification=edu[:195],
                    source_url=url,
                )
            )
        if discovered % 1000 == 0:
            db.session.commit()

    db.session.add(
        SourceDocument(
            document_title=source_name,
            document_url=url,
            document_type="csv",
            content_hash=c_hash,
            verification_status="secondary_public",
            extraction_confidence=0.97,
        )
    )
    reg = SourceRegistry.query.filter_by(code="tcpd_rajya_sabha").first()
    if reg:
        reg.last_synced_at = datetime.now(timezone.utc)
        reg.last_health_status = "healthy"
    db.session.commit()
    return {"discovered": discovered, "created": created, "updated": updated, "skipped": skipped}


def ingest_myneta_affidavit_csv(url: str, year: int, source_name: str) -> dict[str, int]:
    """Import Form 26 asset, liability, criminal, and education rows from DataMeet MyNeta CSVs."""
    text, c_hash = _download_text_or_gz(url)
    if SourceDocument.query.filter_by(content_hash=c_hash, document_url=url).first():
        return {"discovered": 0, "created": 0, "affidavits_added": 0, "skipped": 0}

    caches = _load_caches()
    reader = csv.DictReader(io.StringIO(text))
    discovered = created = affidavits_added = skipped = 0

    existing_aff_pairs = set(
        db.session.query(CandidateAffidavit.candidate_id, CandidateAffidavit.declaration_year).all()
    )

    for row in reader:
        discovered += 1
        raw_name = (row.get("Candidate") or row.get("candidate") or "").strip()
        if not raw_name:
            skipped += 1
            continue
        name = normalize_name(raw_name)
        st_code = (row.get("ST_CODE") or "").strip()
        state = ST_CODE_MAP.get(st_code, canonicalize_state(row.get("State") or "India"))
        const_name = normalize_name(row.get("Constituency") or "")

        key = (name.lower(), state.lower())
        cand_obj = caches["cand_by_name_state"].get(key)
        if not cand_obj:
            p_raw = (row.get("Party") or "IND").strip()
            party_obj = _get_or_create_party_cached(caches, p_raw)
            cand_obj = Candidate(
                full_name=name[:175],
                party_id=party_obj.id,
                state=state[:95],
                candidate_type="Candidate",
                role_category="candidate",
                verification_status="secondary_public",
            )
            db.session.add(cand_obj)
            db.session.flush()
            caches["cand_by_name_state"][key] = cand_obj
            created += 1

        decl_yr = _safe_int(row.get("Year")) or year
        if (cand_obj.id, decl_yr) not in existing_aff_pairs:
            existing_aff_pairs.add((cand_obj.id, decl_yr))
            tot_assets = _safe_int(row.get("Total Assets"))
            tot_liab = _safe_int(row.get("Total Liabilities"))
            crim_cnt = _safe_int(row.get("Criminal Cases")) or 0
            edu = (row.get("Education") or "").strip() or None
            cases = (
                [{"category": "Affidavit Declared Cases", "status": "Pending", "convicted": False, "details": f"{crim_cnt} case(s) declared in {decl_yr} MyNeta/Form 26 archive."}]
                if crim_cnt > 0
                else []
            )
            assets_disp = f"Rs {tot_assets:,}" if tot_assets is not None else None
            liab_disp = f"Rs {tot_liab:,}" if tot_liab is not None else None

            aff = CandidateAffidavit(
                candidate_id=cand_obj.id,
                declaration_year=decl_yr,
                education=edu,
                declared_assets=assets_disp,
                declared_liabilities=liab_disp,
                declared_criminal_cases=cases,
                source_url=url,
                verification_status="secondary_public",
            )
            db.session.add(aff)
            affidavits_added += 1

        if discovered % 2500 == 0:
            db.session.commit()

    db.session.add(
        SourceDocument(
            document_title=source_name,
            document_url=url,
            document_type="csv",
            content_hash=c_hash,
            verification_status="secondary_public",
            extraction_confidence=0.94,
        )
    )
    reg = SourceRegistry.query.filter_by(code="datameet_myneta_affidavits").first()
    if reg:
        reg.last_synced_at = datetime.now(timezone.utc)
        reg.last_health_status = "healthy"
    db.session.commit()
    return {"discovered": discovered, "created": created, "affidavits_added": affidavits_added, "skipped": skipped}


def ingest_wikidata_executives_and_legislators(limit: int = 3000) -> dict[str, int]:
    """
    Fetch Indian Chief Ministers, Union Cabinet Ministers, Governors, MLCs, and MPs from Wikidata SPARQL
    with Hindi/Bengali aliases and official portraits.
    """
    ensure_states_seeded()
    sparql = f"""
    SELECT DISTINCT ?item ?itemLabel ?itemLabelHi ?itemLabelBn ?roleLabel ?partyLabel ?image WHERE {{
      ?item wdt:P31 wd:Q5 ;
            wdt:P27 wd:Q668 ;
            wdt:P39 ?role .
      {{
        VALUES ?role {{
          wd:Q192711 wd:Q16556694 wd:Q17204386 wd:Q56022038 wd:Q17782906
          wd:Q1416501 wd:Q3440901
          wd:Q55192424 wd:Q55192423 wd:Q55192422 wd:Q55192419 wd:Q55192418 wd:Q55192421 wd:Q141246029
          wd:Q55020138 wd:Q53761260 wd:Q221922 wd:Q55018639
          wd:Q70954643 wd:Q21448297 wd:Q25623551 wd:Q6364703 wd:Q28481413
          wd:Q70954187 wd:Q1748927 wd:Q70951203 wd:Q63438501 wd:Q18727576
          wd:Q12991748 wd:Q18727717 wd:Q110619618 wd:Q12983261
        }}
      }}
      UNION
      {{
        ?role rdfs:label ?rLabelEn .
        FILTER(LANG(?rLabelEn) = "en" && (
          CONTAINS(LCASE(?rLabelEn), "chief minister of ") ||
          CONTAINS(LCASE(?rLabelEn), "governor of ")
        ) && !CONTAINS(LCASE(?rLabelEn), "reserve bank"))
      }}
      OPTIONAL {{ ?item wdt:P102 ?party . }}
      OPTIONAL {{ ?item wdt:P18 ?image . }}
      OPTIONAL {{ ?item rdfs:label ?itemLabelHi . FILTER(LANG(?itemLabelHi) = "hi") }}
      OPTIONAL {{ ?item rdfs:label ?itemLabelBn . FILTER(LANG(?itemLabelBn) = "bn") }}
      SERVICE wikibase:label {{ bd:serviceParam wikibase:language "en" . }}
    }} LIMIT {int(limit)}
    """
    resp = requests.get(
        "https://query.wikidata.org/sparql",
        params={"query": sparql},
        headers={**HEADERS, "Accept": "application/sparql-results+json"},
        timeout=30,
    )
    resp.raise_for_status()
    bindings = resp.json().get("results", {}).get("bindings", [])

    caches = _load_caches()
    cand_by_name_only: dict[str, Candidate] = {}
    ambiguous_names_only: set[str] = set()
    for st_key, c_obj in caches["cand_by_name_state"].items():
        if st_key[0] in cand_by_name_only and cand_by_name_only[st_key[0]].id != c_obj.id:
            ambiguous_names_only.add(st_key[0])
        else:
            cand_by_name_only[st_key[0]] = c_obj

    existing_ministers = set(
        db.session.query(Minister.candidate_id, Minister.office_title).all()
    )
    existing_mlcs = set(
        db.session.query(StateAssemblyMember.candidate_id, StateAssemblyMember.house)
        .filter(StateAssemblyMember.house == "Vidhan Parishad")
        .all()
    )
    created = updated = 0

    for b in bindings:
        name = normalize_name(b.get("itemLabel", {}).get("value", ""))
        if not name or name.startswith("Q"):
            continue
        qid = b["item"]["value"].split("/")[-1]
        role = b.get("roleLabel", {}).get("value", "Public Representative")
        if "reserve bank" in role.lower():
            continue
        party_raw = b.get("partyLabel", {}).get("value", "Independent")
        img_raw = b.get("image", {}).get("value")
        hi_lbl = b.get("itemLabelHi", {}).get("value")
        bn_lbl = b.get("itemLabelBn", {}).get("value")

        cand_obj = caches["cand_by_pid"].get(qid)
        if not cand_obj and name.lower() not in ambiguous_names_only:
            cand_obj = cand_by_name_only.get(name.lower())

        party_obj = _get_or_create_party_cached(caches, party_raw)

        aliases = ", ".join(x for x in (hi_lbl, bn_lbl) if x and x != name) or None
        role_low = role.lower()
        is_mlc = "legislative council" in role_low
        is_gov = "governor" in role_low
        is_cm_or_pm = "minister" in role_low

        # Infer state when role explicitly names one (e.g. "Governor of Bihar", "Member of Bihar Legislative Council")
        inferred_state = "India"
        for st_name in STATES_28 + UTS_8:
            if st_name.lower() in role_low:
                inferred_state = st_name
                break

        if not cand_obj:
            cand_type = "Governor" if is_gov else ("Minister" if is_cm_or_pm else ("MLC" if is_mlc else "MP"))
            role_cat = "appointed_official" if is_gov else "elected_representative"
            house_val = "Vidhan Parishad" if is_mlc else None
            cand_obj = Candidate(
                full_name=name[:175],
                external_pid=qid,
                aliases=aliases,
                party_id=party_obj.id,
                state=inferred_state,
                candidate_type=cand_type,
                role_category=role_cat,
                house=house_val,
                photograph_url=img_raw,
                previous_offices=role,
                verification_status="secondary_public",
            )
            db.session.add(cand_obj)
            db.session.flush()
            caches["cand_by_pid"][qid] = cand_obj
            created += 1
        else:
            if not cand_obj.photograph_url and img_raw:
                cand_obj.photograph_url = img_raw
            if aliases and not cand_obj.aliases:
                cand_obj.aliases = aliases
            if is_mlc and not cand_obj.house:
                cand_obj.house = "Vidhan Parishad"
                if cand_obj.candidate_type == "Candidate":
                    cand_obj.candidate_type = "MLC"
                cand_obj.role_category = "elected_representative"
            updated += 1

        if is_mlc and (cand_obj.id, "Vidhan Parishad") not in existing_mlcs:
            existing_mlcs.add((cand_obj.id, "Vidhan Parishad"))
            db.session.add(
                StateAssemblyMember(
                    candidate_id=cand_obj.id,
                    house="Vidhan Parishad",
                    state=inferred_state,
                    constituency_name=role[:155],
                    party_name=party_obj.party_name[:155],
                    is_current=False,
                    source_url=f"https://www.wikidata.org/wiki/{qid}",
                )
            )

        if (is_cm_or_pm or is_gov) and (cand_obj.id, role[:195]) not in existing_ministers:
            existing_ministers.add((cand_obj.id, role[:195]))
            db.session.add(
                Minister(
                    candidate_id=cand_obj.id,
                    office_title=role[:195],
                    jurisdiction=inferred_state,
                    source_url=f"https://www.wikidata.org/wiki/{qid}",
                )
            )

    reg = SourceRegistry.query.filter_by(code="wikidata_india").first()
    if reg:
        reg.last_synced_at = datetime.now(timezone.utc)
        reg.last_health_status = "healthy"
    db.session.commit()
    return {"discovered": len(bindings), "created": created, "updated": updated}


def recompute_geographic_coverage():
    """Aggregate live candidate, representative, constituency, election, and affidavit counts for all 28 States + 8 UTs."""
    ensure_states_seeded()
    all_regions = StateUT.query.all()

    cand_counts = dict(db.session.query(Candidate.state, func.count(Candidate.id)).group_by(Candidate.state).all())
    rep_counts = dict(
        db.session.query(Candidate.state, func.count(Candidate.id))
        .filter(Candidate.role_category == "elected_representative")
        .group_by(Candidate.state)
        .all()
    )
    pc_counts = dict(
        db.session.query(Constituency.state, func.count(Constituency.id))
        .filter(Constituency.constituency_type == "Lok Sabha")
        .group_by(Constituency.state)
        .all()
    )
    ae_counts = dict(
        db.session.query(Election.state, func.count(func.distinct(Election.election_year)))
        .filter(Election.election_type == "Vidhan Sabha")
        .group_by(Election.state)
        .all()
    )
    hist_counts = dict(
        db.session.query(Election.state, func.count(func.distinct(Election.election_year)))
        .group_by(Election.state)
        .all()
    )
    aff_counts = dict(
        db.session.query(Candidate.state, func.count(CandidateAffidavit.id))
        .join(CandidateAffidavit, Candidate.id == CandidateAffidavit.candidate_id)
        .group_by(Candidate.state)
        .all()
    )

    now = datetime.now(timezone.utc)
    for reg in all_regions:
        st = reg.name
        t_cands = cand_counts.get(st, 0)
        t_reps = rep_counts.get(st, 0)
        t_pc = pc_counts.get(st, 0)
        t_ae = ae_counts.get(st, 0)
        t_hist = hist_counts.get(st, 0)
        t_aff = aff_counts.get(st, 0)

        missing = []
        if t_pc == 0:
            missing.append("Lok Sabha constituencies")
        if t_ae == 0:
            missing.append("Vidhan Sabha elections")
        if t_aff == 0:
            missing.append("Form 26 affidavits")

        status = "complete" if (t_cands > 0 and not missing) else ("partial" if t_cands > 0 else "missing")

        cov = GeographicCoverage.query.filter_by(state_name=st).first()
        if not cov:
            cov = GeographicCoverage(state_name=st, region_type=reg.state_type)
            db.session.add(cov)

        cov.region_type = reg.state_type
        cov.parliamentary_constituencies_count = t_pc
        cov.assembly_elections_count = t_ae
        cov.total_candidates = t_cands
        cov.elected_representatives = t_reps
        cov.historical_elections_count = t_hist
        cov.affidavits_count = t_aff
        cov.coverage_status = status
        cov.missing_datasets = ", ".join(missing) if missing else None
        cov.last_synced_at = now

    db.session.commit()


def compute_database_coverage_stats() -> dict[str, Any]:
    """Return exact, non-estimated database totals across all Indian political roles & regions."""
    ensure_states_seeded()
    if GeographicCoverage.query.count() == 0:
        recompute_geographic_coverage()
    total_unique_politicians = Candidate.query.count()
    total_unique_candidates = Candidate.query.filter(
        Candidate.id.in_(db.session.query(CandidateElectionRecord.candidate_id).distinct())
    ).count()
    total_current_mps = Candidate.query.filter_by(candidate_type="MP", is_current=True).count()
    total_former_mps = Candidate.query.filter_by(candidate_type="MP", is_current=False).count()
    total_current_mlas = Candidate.query.filter_by(candidate_type="MLA", is_current=True).count()
    total_former_mlas = Candidate.query.filter_by(candidate_type="MLA", is_current=False).count()
    total_mlcs = StateAssemblyMember.query.filter_by(house="Vidhan Parishad").count()
    total_ministers = Minister.query.count()
    total_election_records = CandidateElectionRecord.query.count()
    total_affidavits = CandidateAffidavit.query.count()
    total_verified = Candidate.query.filter_by(verification_status="verified_official").count()
    total_unverified = total_unique_politicians - total_verified
    total_source_documents = SourceDocument.query.count()
    total_conflicts = DataConflictReview.query.filter_by(status="open").count()
    successful_imports = DataSyncJob.query.filter_by(status="completed").count()
    failed_imports = DataSyncJob.query.filter_by(status="failed").count()

    cov_rows = GeographicCoverage.query.order_by(GeographicCoverage.total_candidates.desc()).all()
    states_covered = sum(1 for r in cov_rows if r.region_type == "State" and r.total_candidates > 0)
    uts_covered = sum(1 for r in cov_rows if r.region_type == "Union Territory" and r.total_candidates > 0)

    return {
        "totals": {
            "unique_politicians": total_unique_politicians,
            "unique_election_candidates": total_unique_candidates,
            "current_mps": total_current_mps,
            "former_mps": total_former_mps,
            "current_mlas": total_current_mlas,
            "former_mlas": total_former_mlas,
            "mlcs": total_mlcs,
            "ministers_and_governors": total_ministers,
            "historical_election_records": total_election_records,
            "affidavits": total_affidavits,
            "verified_official_records": total_verified,
            "secondary_and_unverified_records": total_unverified,
            "open_conflict_reviews": total_conflicts,
            "source_documents": total_source_documents,
            "states_covered": states_covered,
            "total_states": 28,
            "uts_covered": uts_covered,
            "total_uts": 8,
            "successful_imports": successful_imports,
            "failed_imports": failed_imports,
        },
        "regions": [r.to_dict() for r in cov_rows],
    }
