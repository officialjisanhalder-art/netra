import re
from datetime import datetime, timezone
from typing import Any
import requests
from bs4 import BeautifulSoup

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
    DataChangeHistory,
)
from services.document_extractor import compute_sha256, normalize_name, normalize_party
from services.ocr_pipeline import KNOWN_PARTIES

HEADERS = {"User-Agent": "NETRA-CivicEnricher/1.0 (civic-transparency)"}
WIKIDATA_API = "https://www.wikidata.org/w/api.php"
WIKIPEDIA_SUMMARY_API = "https://en.wikipedia.org/api/rest_v1/page/summary"
WIKIPEDIA_PARSE_API = "https://en.wikipedia.org/w/api.php"
MYNETA_BASE = "https://www.myneta.info"

_ATTEMPTED_QUERIES: set[str] = set()
_BACKFILL_ATTEMPTED: set[int] = set()


def _resolve_qid_labels(qids: list[str]) -> dict[str, str]:
    clean_ids = [q for q in qids if q and q.startswith("Q")]
    if not clean_ids:
        return {}
    try:
        resp = requests.get(
            WIKIDATA_API,
            params={
                "action": "wbgetentities",
                "ids": "|".join(clean_ids[:40]),
                "props": "labels",
                "languages": "en",
                "format": "json",
            },
            headers=HEADERS,
            timeout=6,
        )
        resp.raise_for_status()
        entities = resp.json().get("entities", {})
        return {
            qid: ent.get("labels", {}).get("en", {}).get("value", qid)
            for qid, ent in entities.items()
        }
    except requests.RequestException:
        return {}


def _extract_claim_qids(claims: dict[str, Any], prop: str) -> list[str]:
    values: list[str] = []
    for st in claims.get(prop, []):
        val = st.get("mainsnak", {}).get("datavalue", {}).get("value")
        if isinstance(val, dict) and val.get("id"):
            values.append(val["id"])
    return values


def _extract_claim_strings(claims: dict[str, Any], prop: str) -> list[str]:
    values: list[str] = []
    for st in claims.get(prop, []):
        val = st.get("mainsnak", {}).get("datavalue", {}).get("value")
        if isinstance(val, str):
            values.append(val)
    return values


def _is_indian_politician(claims: dict[str, Any], description: str) -> bool:
    humans = _extract_claim_qids(claims, "P31")
    if "Q5" not in humans:
        return False
    citizenships = _extract_claim_qids(claims, "P27")
    occupations = _extract_claim_qids(claims, "P106")
    positions = _extract_claim_qids(claims, "P39")
    parties = _extract_claim_qids(claims, "P102")
    desc_lower = (description or "").lower()

    is_indian = "Q668" in citizenships or "india" in desc_lower or "indian" in desc_lower
    has_political_signal = (
        "Q82955" in occupations
        or bool(positions)
        or bool(parties)
        or any(
            kw in desc_lower
            for kw in ("politician", "minister", "member of parliament", "lok sabha", "rajya sabha", "mla", "mp")
        )
    )
    return is_indian and has_political_signal


def _infer_candidate_type(positions_labels: list[str], description: str) -> str:
    joined = " ".join(positions_labels + [description or ""]).lower()
    if "lok sabha" in joined or "rajya sabha" in joined or "member of parliament" in joined:
        return "MP"
    if "legislative assembly" in joined or "mla" in joined or "chief minister" in joined:
        return "MLA"
    return "Candidate"


def _infer_state(constituency_name: str, description: str, positions_labels: list[str]) -> str:
    joined = " ".join([constituency_name or "", description or ""] + positions_labels).lower()
    indian_states = [
        "Andhra Pradesh", "Arunachal Pradesh", "Assam", "Bihar", "Chhattisgarh", "Delhi",
        "Goa", "Gujarat", "Haryana", "Himachal Pradesh", "Jharkhand", "Karnataka", "Kerala",
        "Madhya Pradesh", "Maharashtra", "Manipur", "Meghalaya", "Mizoram", "Nagaland",
        "Odisha", "Punjab", "Rajasthan", "Sikkim", "Tamil Nadu", "Telangana", "Tripura",
        "Uttar Pradesh", "Uttarakhand", "West Bengal", "Jammu and Kashmir", "Puducherry",
    ]
    for st in indian_states:
        if st.lower() in joined:
            return st
    return "India"


def _fetch_wikipedia_details(sitelink_title: str) -> dict[str, Any]:
    """Parse Wikipedia Summary + Infobox (Constituency, Occupation, Education, Photo) & Electoral History."""
    details: dict[str, Any] = {
        "constituency": None,
        "occupation": None,
        "education": None,
        "party_history": None,
        "biography": None,
        "photograph_url": None,
        "wiki_url": None,
        "elections": [],
    }
    if not sitelink_title:
        return details

    try:
        sum_resp = requests.get(
            f"{WIKIPEDIA_SUMMARY_API}/{sitelink_title.replace(' ', '_')}",
            headers=HEADERS,
            timeout=5,
        )
        if sum_resp.status_code == 200:
            sdata = sum_resp.json()
            if sdata.get("type") != "disambiguation":
                ext = (sdata.get("extract") or "").strip()
                desc = (sdata.get("description") or "").strip()
                combined_hint = f"{ext} {desc}".lower()
                if any(k in combined_hint for k in ("politician", "minister", "parliament", "assembly", "mla", "mp", "party", "congress", "bjp", "india")):
                    if ext:
                        details["biography"] = ext[:1200]
                    thumb = (sdata.get("thumbnail") or {}).get("source")
                    if thumb:
                        details["photograph_url"] = thumb
                    details["wiki_url"] = ((sdata.get("content_urls") or {}).get("desktop") or {}).get("page")
    except requests.RequestException:
        pass

    try:
        resp = requests.get(
            WIKIPEDIA_PARSE_API,
            params={"action": "parse", "page": sitelink_title, "prop": "text", "format": "json"},
            headers=HEADERS,
            timeout=8,
        )
        if resp.status_code != 200:
            return details
        html = resp.json().get("parse", {}).get("text", {}).get("*", "")
        if not html:
            return details
    except requests.RequestException:
        return details

    soup = BeautifulSoup(html, "html.parser")
    ib = soup.find("table", class_="infobox")
    if ib:
        constituencies: list[str] = []
        for tr in ib.find_all("tr"):
            th = tr.find("th")
            td = tr.find("td")
            if not th or not td:
                continue
            key = th.get_text(" ", strip=True).lower()
            val = re.sub(r"\[\d+\]", "", td.get_text(" ", strip=True)).strip()
            if not val:
                continue
            if "constituency" in key and val not in constituencies:
                constituencies.append(val.split(",")[0].strip())
            elif key in ("occupation", "profession") and not details["occupation"]:
                details["occupation"] = val
            elif key in ("education", "alma mater") and not details["education"]:
                details["education"] = val
            elif "other political affiliations" in key and not details["party_history"]:
                details["party_history"] = val

        if constituencies:
            # Prefer a constituency that isn't a vague region if multiple
            details["constituency"] = constituencies[0]

    # Parse Electoral history wikitable if present
    for tbl in soup.find_all("table", class_="wikitable"):
        headers = [th.get_text(" ", strip=True).lower() for th in tbl.find_all("th")]
        if not any("year" in h for h in headers) or not any("constituency" in h or "seat" in h for h in headers):
            continue
        col_idx = {h: idx for idx, h in enumerate(headers)}
        year_col = next((i for h, i in col_idx.items() if "year" in h), None)
        const_col = next((i for h, i in col_idx.items() if "constituency" in h or "seat" in h), None)
        house_col = next((i for h, i in col_idx.items() if "house" in h or "election" in h), None)
        votes_col = next((i for h, i in col_idx.items() if h == "votes" or "votes" in h), None)
        pct_col = next((i for h, i in col_idx.items() if "%" in h or "percentage" in h or "share" in h), None)
        res_col = next((i for h, i in col_idx.items() if "result" in h or "outcome" in h), None)

        if year_col is None or const_col is None:
            continue

        for tr in tbl.find_all("tr")[1:]:
            cells = [re.sub(r"\[\d+\]", "", c.get_text(" ", strip=True)).strip() for c in tr.find_all(["td", "th"])]
            if len(cells) <= max(year_col, const_col):
                continue
            yr_m = re.search(r"\b(19\d\d|20[0-3]\d)\b", cells[year_col])
            if not yr_m:
                continue
            yr = int(yr_m.group(1))
            c_name = cells[const_col].split(",")[0].strip()
            if not c_name or len(c_name) > 80:
                continue

            votes_val = None
            if votes_col is not None and votes_col < len(cells):
                v_clean = re.sub(r"[^\d]", "", cells[votes_col])
                if v_clean:
                    votes_val = int(v_clean)

            pct_val = None
            if pct_col is not None and pct_col < len(cells):
                p_m = re.search(r"(\d+(?:\.\d+)?)", cells[pct_col])
                if p_m:
                    pct_val = float(p_m.group(1))

            house_val = cells[house_col] if house_col is not None and house_col < len(cells) else "Lok Sabha"
            el_type = "Vidhan Sabha" if "assembly" in house_val.lower() or "vidhan" in house_val.lower() else "Lok Sabha"
            res_val = cells[res_col] if res_col is not None and res_col < len(cells) else "Won"

            details["elections"].append(
                {
                    "year": yr,
                    "constituency": c_name,
                    "election_type": el_type,
                    "votes": votes_val,
                    "vote_percentage": pct_val,
                    "result": res_val if res_val else "Contested",
                }
            )
        if details["elections"]:
            break

    return details


def _fetch_myneta_affidavit(full_name: str) -> dict[str, Any] | None:
    """Politely fetch sworn Form 26 affidavit summary from ADR / MyNeta public archive."""
    try:
        search_resp = requests.get(
            f"{MYNETA_BASE}/search_myneta.php",
            params={"q": full_name},
            headers=HEADERS,
            timeout=8,
        )
        if search_resp.status_code != 200:
            return None
    except requests.RequestException:
        return None

    soup = BeautifulSoup(search_resp.text, "html.parser")
    norm_target = re.sub(r"\s+", " ", full_name.lower()).strip()

    candidate_href = None
    for a in soup.find_all("a", href=True):
        href = a["href"]
        if "candidate.php" not in href or "unioncouncil" in href.lower():
            continue
        anchor_text = re.sub(r"\s+", " ", a.get_text(" ", strip=True).lower()).strip()
        if anchor_text == norm_target or anchor_text.replace(" ", "") == norm_target.replace(" ", ""):
            candidate_href = href if href.startswith("http") else f"{MYNETA_BASE}{href if href.startswith('/') else '/' + href}"
            break

    if not candidate_href:
        return None

    try:
        page_resp = requests.get(candidate_href, headers=HEADERS, timeout=8)
        if page_resp.status_code != 200:
            return None
    except requests.RequestException:
        return None

    psoup = BeautifulSoup(page_resp.text, "html.parser")
    title_str = psoup.title.string.strip() if psoup.title and psoup.title.string else ""
    lines = psoup.get_text("\n", strip=True).splitlines()

    # Extract year from URL e.g. /LokSabha2024/ or /WestBengal2021/
    yr_m = re.search(r"(20\d\d|19\d\d)", candidate_href)
    decl_year = int(yr_m.group(1)) if yr_m else 2024

    # Extract Constituency & State from title: "...Constituency- VARANASI(UTTAR PRADESH) - Affidavit..."
    constituency = None
    state = None
    cm = re.search(r"Constituency-\s*([^(]+)\(([^)]+)\)", title_str, flags=re.I)
    if cm:
        constituency = normalize_name(cm.group(1).strip())
        paren = normalize_name(cm.group(2).strip())
        # Check if paren is a state name
        inferred = _infer_state("", paren, [])
        if inferred != "India":
            state = inferred

    profession = None
    assets = None
    liabilities = None
    edu_cat = None
    edu_detail = None
    criminal_count = 0
    cases: list[dict[str, Any]] = []

    for i, ln in enumerate(lines):
        nxt = lines[i + 1].replace("\xa0", " ").strip() if i + 1 < len(lines) else ""
        if ln == "Self Profession:" and nxt:
            profession = nxt
        elif ln == "Assets:" and nxt:
            assets = nxt
        elif ln == "Liabilities:" and nxt:
            liabilities = nxt
        elif ln == "Educational Details":
            if nxt.startswith("Category:"):
                edu_cat = nxt.replace("Category:", "").strip()
            if i + 2 < len(lines):
                edu_detail = lines[i + 2].strip()
        elif ln == "Number of Criminal Cases:" and nxt.isdigit():
            criminal_count = int(nxt)
        elif ln == "Details of Criminal Cases" and nxt == "Brief Details of IPC / BNS":
            # Collect brief IPC/BNS lines
            j = i + 2
            while j + 1 < len(lines) and len(cases) < 5:
                if lines[j].isdigit() and "charges related to" in lines[j + 1]:
                    cases.append(
                        {
                            "category": lines[j + 1].strip(),
                            "status": "Pending",
                            "convicted": False,
                            "details": f"{lines[j]} count(s) declared in Form 26 affidavit ({decl_year}).",
                        }
                    )
                    j += 2
                else:
                    break

    if criminal_count > 0 and not cases:
        cases.append(
            {
                "category": "Declared Criminal Cases (Form 26)",
                "status": "Pending",
                "convicted": False,
                "details": f"{criminal_count} case(s) declared in {decl_year} election affidavit.",
            }
        )

    return {
        "source_url": candidate_href,
        "declaration_year": decl_year,
        "constituency": constituency,
        "state": state,
        "profession": profession,
        "declared_assets": assets,
        "declared_liabilities": liabilities,
        "education": edu_cat or edu_detail,
        "education_institution": edu_detail,
        "declared_criminal_cases": cases,
        "criminal_count": criminal_count,
    }


def _apply_enrichment(
    cand: Candidate,
    wiki_details: dict[str, Any],
    myneta: dict[str, Any] | None,
    actor: str = "live_enrichment",
):
    """Persist Wikipedia & MyNeta enrichment onto an existing Candidate without overwriting valid official data."""
    best_const = (myneta.get("constituency") if myneta else None) or wiki_details.get("constituency")
    if myneta and myneta.get("state") and (not cand.state or cand.state == "India"):
        cand.state = myneta["state"]

    if best_const and not cand.constituency_id:
        clean_c = normalize_name(re.sub(r"\s+(Lok Sabha|Vidhan Sabha)\s+constituency$", "", best_const, flags=re.I))
        const_obj = Constituency.query.filter(Constituency.constituency_name.ilike(clean_c)).first()
        if not const_obj:
            const_obj = Constituency(
                constituency_name=clean_c,
                state=cand.state or "India",
                constituency_type="Lok Sabha" if cand.candidate_type == "MP" else "Vidhan Sabha",
            )
            db.session.add(const_obj)
            db.session.flush()
        cand.constituency_id = const_obj.id

    if wiki_details.get("biography") and not cand.biography:
        cand.biography = wiki_details["biography"]

    if wiki_details.get("photograph_url") and not cand.photograph_url:
        cand.photograph_url = wiki_details["photograph_url"]

    if wiki_details.get("wiki_url"):
        w_url = wiki_details["wiki_url"]
        if not Source.query.filter_by(candidate_id=cand.id, source_url=w_url).first():
            db.session.add(
                Source(
                    candidate_id=cand.id,
                    source_name="Wikipedia Biographical & Electoral Summary",
                    source_url=w_url,
                    source_type="secondary_public",
                    extraction_confidence=0.9,
                    data_version=1,
                )
            )

    if wiki_details.get("party_history") and (not cand.party_history or cand.party_history == (cand.party.party_name if cand.party else "")):
        cand.party_history = wiki_details["party_history"]

    # Add historical election records from Wikipedia if candidate has fewer than 2 terms recorded
    existing_yr_types = {
        (er.election.election_year, er.election.election_type)
        for er in cand.election_records
        if er.election
    }
    if len(cand.election_records) < 2 and wiki_details.get("elections"):
        for er in wiki_details["elections"][:6]:
            if (er["year"], er["election_type"]) in existing_yr_types:
                continue
            existing_yr_types.add((er["year"], er["election_type"]))
            c_obj = Constituency.query.filter(Constituency.constituency_name.ilike(er["constituency"])).first()
            if not c_obj:
                c_obj = Constituency(
                    constituency_name=normalize_name(er["constituency"]),
                    state=cand.state or "India",
                    constituency_type=er["election_type"],
                )
                db.session.add(c_obj)
                db.session.flush()
            el = Election.query.filter_by(
                election_type=er["election_type"],
                election_year=er["year"],
                constituency_id=c_obj.id,
            ).first()
            if not el:
                el = Election(
                    election_type=er["election_type"],
                    election_year=er["year"],
                    state=cand.state or "India",
                    constituency_id=c_obj.id,
                )
                db.session.add(el)
                db.session.flush()
            db.session.add(
                CandidateElectionRecord(
                    candidate_id=cand.id,
                    election_id=el.id,
                    party_id=cand.party_id,
                    election_result=er["result"],
                    vote_count=er["votes"],
                    vote_percentage=er["vote_percentage"],
                )
            )

    # Add sworn Form 26 affidavit from MyNeta if missing
    if myneta and not cand.affidavits:
        aff = CandidateAffidavit(
            candidate_id=cand.id,
            declaration_year=myneta["declaration_year"],
            education=myneta["education"],
            education_institution=myneta["education_institution"],
            profession=myneta["profession"] or wiki_details.get("occupation"),
            declared_assets=myneta["declared_assets"],
            declared_liabilities=myneta["declared_liabilities"],
            declared_criminal_cases=myneta["declared_criminal_cases"],
            source_url=myneta["source_url"],
            verification_status="secondary_public",
        )
        db.session.add(aff)
        db.session.flush()

        if myneta["declared_assets"]:
            db.session.add(
                CandidateAsset(
                    candidate_id=cand.id,
                    affidavit_id=aff.id,
                    declaration_year=myneta["declaration_year"],
                    asset_type="total",
                    amount_display=myneta["declared_assets"],
                    source_url=myneta["source_url"],
                )
            )
        if myneta["declared_liabilities"]:
            db.session.add(
                CandidateLiability(
                    candidate_id=cand.id,
                    affidavit_id=aff.id,
                    declaration_year=myneta["declaration_year"],
                    amount_display=myneta["declared_liabilities"],
                    source_url=myneta["source_url"],
                )
            )
        for c in myneta["declared_criminal_cases"]:
            db.session.add(
                CandidateCriminalCase(
                    candidate_id=cand.id,
                    affidavit_id=aff.id,
                    declaration_year=myneta["declaration_year"],
                    category=c.get("category"),
                    legal_status=c.get("status", "Pending"),
                    convicted=bool(c.get("convicted", False)),
                    details=c.get("details"),
                    source_url=myneta["source_url"],
                )
            )

        existing_src = Source.query.filter_by(candidate_id=cand.id, source_url=myneta["source_url"]).first()
        if not existing_src:
            db.session.add(
                Source(
                    candidate_id=cand.id,
                    source_name=f"ADR / MyNeta ({myneta['declaration_year']} Form 26 Affidavit)",
                    source_url=myneta["source_url"],
                    source_type="secondary_public",
                    publication_year=myneta["declaration_year"],
                    extraction_confidence=0.95,
                    data_version=1,
                )
            )
            db.session.add(
                DataChangeHistory(
                    candidate_id=cand.id,
                    table_name="candidate_affidavits",
                    record_id=aff.id,
                    change_type="insert",
                    field_name="declared_assets",
                    new_value=myneta["declared_assets"] or "Affidavit imported",
                    source_url=myneta["source_url"],
                    changed_by=actor,
                )
            )


def enrich_existing_candidate(cand: Candidate) -> bool:
    """Backfill missing biography, photo, constituency, election history, and MyNeta Form 26 data."""
    if cand.id in _BACKFILL_ATTEMPTED:
        return False
    if (
        cand.affidavits
        and cand.constituency_id
        and cand.biography
        and cand.photograph_url
        and len(cand.election_records) >= 2
    ):
        return False
    _BACKFILL_ATTEMPTED.add(cand.id)

    wiki_title = cand.full_name.replace(" ", "_")
    wiki_details = _fetch_wikipedia_details(wiki_title)
    myneta = None if cand.affidavits else _fetch_myneta_affidavit(cand.full_name)
    has_updates = any(
        [
            wiki_details.get("biography"),
            wiki_details.get("photograph_url"),
            wiki_details.get("constituency"),
            wiki_details.get("elections"),
            myneta,
        ]
    )
    if not has_updates:
        return False
    try:
        _apply_enrichment(cand, wiki_details, myneta, actor="live_backfill")
        db.session.commit()
        return True
    except Exception:
        db.session.rollback()
        return False


def fetch_and_ingest_indian_politician(query: str, force: bool = False) -> list[Candidate]:
    """
    Discover real Indian politicians online via Wikidata + Wikipedia + ADR/MyNeta
    and store them in the database with full source provenance.
    """
    clean_q = re.sub(r"\s+", " ", (query or "").strip())
    if len(clean_q) < 4:
        return []
    cache_key = clean_q.lower()
    if not force and cache_key in _ATTEMPTED_QUERIES:
        return []
    _ATTEMPTED_QUERIES.add(cache_key)

    try:
        search_resp = requests.get(
            WIKIDATA_API,
            params={
                "action": "wbsearchentities",
                "search": clean_q,
                "language": "en",
                "format": "json",
                "limit": 5,
            },
            headers=HEADERS,
            timeout=6,
        )
        search_resp.raise_for_status()
        search_hits = search_resp.json().get("search", [])
    except requests.RequestException:
        return []

    if not search_hits:
        return []

    hit_ids = [h["id"] for h in search_hits if h.get("id")]
    hit_label_map = {h["id"]: h.get("label") for h in search_hits if h.get("id")}
    hit_desc_map = {h["id"]: h.get("description", "") for h in search_hits if h.get("id")}
    try:
        ent_resp = requests.get(
            WIKIDATA_API,
            params={
                "action": "wbgetentities",
                "ids": "|".join(hit_ids),
                "props": "labels|descriptions|claims|sitelinks",
                "languages": "en|en-gb|en-in|hi|bn",
                "format": "json",
            },
            headers=HEADERS,
            timeout=8,
        )
        ent_resp.raise_for_status()
        entities = ent_resp.json().get("entities", {})
    except requests.RequestException:
        return []

    ingested: list[Candidate] = []

    for qid in hit_ids:
        ent = entities.get(qid)
        if not ent:
            continue
        claims = ent.get("claims", {})
        labels = ent.get("labels", {})
        descriptions = ent.get("descriptions", {})
        sitelink_title = ent.get("sitelinks", {}).get("enwiki", {}).get("title")

        full_name = (
            labels.get("en", {}).get("value")
            or labels.get("en-gb", {}).get("value")
            or labels.get("en-in", {}).get("value")
            or sitelink_title
            or hit_label_map.get(qid)
        )
        desc = descriptions.get("en", {}).get("value") or hit_desc_map.get(qid) or ""
        if not full_name or not _is_indian_politician(claims, desc):
            continue

        aliases_list = []
        for lang in ("hi", "bn"):
            val = labels.get(lang, {}).get("value")
            if val and val != full_name:
                aliases_list.append(val)

        party_qids = _extract_claim_qids(claims, "P102")
        const_qids = _extract_claim_qids(claims, "P768")
        pos_qids = _extract_claim_qids(claims, "P39")
        edu_qids = _extract_claim_qids(claims, "P69")
        occ_qids = _extract_claim_qids(claims, "P106")

        label_map = _resolve_qid_labels(
            party_qids[:2] + const_qids[:2] + pos_qids[:6] + edu_qids[:3] + occ_qids[:3]
        )

        party_label = label_map.get(party_qids[-1]) if party_qids else "Independent"
        const_label = label_map.get(const_qids[-1]) if const_qids else None
        pos_labels = [label_map[q] for q in pos_qids[:6] if q in label_map]
        edu_labels = [label_map[q] for q in edu_qids[:3] if q in label_map]

        images = _extract_claim_strings(claims, "P18")
        photo_url = None
        if images:
            fname = images[0].replace(" ", "_")
            photo_url = f"https://commons.wikimedia.org/wiki/Special:FilePath/{fname}?width=400"

        wiki_url = (
            f"https://en.wikipedia.org/wiki/{sitelink_title.replace(' ', '_')}"
            if sitelink_title
            else f"https://www.wikidata.org/wiki/{qid}"
        )
        bio = desc
        if sitelink_title:
            try:
                sum_resp = requests.get(
                    f"{WIKIPEDIA_SUMMARY_API}/{requests.utils.quote(sitelink_title.replace(' ', '_'))}",
                    headers=HEADERS,
                    timeout=5,
                )
                if sum_resp.status_code == 200:
                    s_data = sum_resp.json()
                    bio = s_data.get("extract") or bio
                    if not photo_url and s_data.get("thumbnail", {}).get("source"):
                        photo_url = s_data["thumbnail"]["source"]
            except requests.RequestException:
                pass

        if (not party_label or party_label == "Independent") and bio:
            bio_lower = bio.lower()
            for canonical_p, kws, _sym in KNOWN_PARTIES:
                if canonical_p == "Independent":
                    continue
                if canonical_p.lower() in bio_lower or any(
                    re.search(rf"(?<!\w){re.escape(kw.lower())}(?!\w)", bio_lower)
                    for kw in kws
                    if kw.isascii() and len(kw) >= 3
                ):
                    party_label = canonical_p
                    break

        wiki_details = _fetch_wikipedia_details(sitelink_title or full_name.replace(" ", "_"))
        myneta = _fetch_myneta_affidavit(full_name)

        state = (
            (myneta.get("state") if myneta else None)
            or _infer_state(const_label or wiki_details.get("constituency") or "", desc, pos_labels)
        )
        cand_type = _infer_candidate_type(pos_labels, desc)

        p_name, p_abbr = normalize_party(party_label or "Independent")
        party_obj = Party.query.filter(
            (Party.party_name.ilike(p_name)) | (Party.party_abbreviation.ilike(p_abbr))
        ).first()
        if not party_obj:
            party_obj = Party(party_name=p_name, party_abbreviation=p_abbr)
            db.session.add(party_obj)
            db.session.flush()

        existing = Candidate.query.filter(Candidate.full_name.ilike(full_name)).first()
        if existing:
            _apply_enrichment(existing, wiki_details, myneta, actor="live_enrichment")
            db.session.commit()
            ingested.append(existing)
            break

        raw_const = const_label or (myneta.get("constituency") if myneta else None) or wiki_details.get("constituency")
        const_obj = None
        if raw_const:
            clean_c = normalize_name(re.sub(r"\s+(Lok Sabha|Vidhan Sabha)\s+constituency$", "", raw_const, flags=re.I))
            const_obj = Constituency.query.filter(Constituency.constituency_name.ilike(clean_c)).first()
            if not const_obj:
                const_obj = Constituency(
                    constituency_name=clean_c,
                    state=state,
                    constituency_type="Lok Sabha" if cand_type == "MP" else "Vidhan Sabha",
                )
                db.session.add(const_obj)
                db.session.flush()

        cand = Candidate(
            full_name=full_name,
            aliases=", ".join(aliases_list) if aliases_list else None,
            party_id=party_obj.id,
            constituency_id=const_obj.id if const_obj else None,
            state=state,
            candidate_type=cand_type,
            photograph_url=photo_url,
            biography=bio,
            previous_offices=", ".join(pos_labels[:4]) if pos_labels else None,
            party_history=wiki_details.get("party_history") or p_name,
            verification_status="secondary_public",
        )
        db.session.add(cand)
        db.session.flush()

        for edu_name in edu_labels[:2]:
            db.session.add(
                CandidateEducation(
                    candidate_id=cand.id,
                    qualification="Declared / Documented Institution",
                    institution=edu_name,
                    source_url=wiki_url,
                )
            )

        wikidata_url = f"https://www.wikidata.org/wiki/{qid}"
        db.session.add(
            Source(
                candidate_id=cand.id,
                source_name=f"Wikidata Public Entity ({qid})",
                source_url=wikidata_url,
                source_type="secondary_public",
                extraction_confidence=0.92,
                data_version=1,
            )
        )
        if sitelink_title:
            db.session.add(
                Source(
                    candidate_id=cand.id,
                    source_name="Wikipedia Biographical & Electoral Summary",
                    source_url=wiki_url,
                    source_type="secondary_public",
                    extraction_confidence=0.9,
                    data_version=1,
                )
            )

        db.session.add(
            SourceDocument(
                candidate_id=cand.id,
                document_title=f"Wikidata Entity {qid} — {full_name}",
                document_url=wikidata_url,
                document_type="json",
                content_hash=compute_sha256(f"{qid}:{full_name}:{desc}"),
                verification_status="secondary_public",
                extraction_confidence=0.92,
            )
        )
        db.session.add(
            DataChangeHistory(
                candidate_id=cand.id,
                table_name="candidates",
                record_id=cand.id,
                change_type="insert",
                field_name="full_name",
                new_value=full_name,
                source_url=wikidata_url,
                changed_by="live_wikidata_fetcher",
            )
        )

        _apply_enrichment(cand, wiki_details, myneta, actor="live_enrichment")
        ingested.append(cand)
        break

    if ingested:
        db.session.commit()
    return ingested
