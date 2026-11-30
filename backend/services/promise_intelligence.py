import io
import re
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from difflib import SequenceMatcher
from typing import Any
from urllib.parse import parse_qs, quote_plus, urlparse
import requests
from bs4 import BeautifulSoup
from pypdf import PdfReader

try:
    from youtube_transcript_api import YouTubeTranscriptApi
except ImportError:
    YouTubeTranscriptApi = None

from models import (
    db,
    Candidate,
    Constituency,
    Party,
    PoliticalPromise,
    PromiseAggregation,
    PromiseResearchJob,
    PromiseSource,
    PromiseTheme,
    PromiseThemeMatch,
)
from services.document_extractor import compute_sha256

HEADERS = {"User-Agent": "NETRA-PromiseIntelligence/1.0 (+civic-transparency)"}
_RESEARCH_EXECUTOR = ThreadPoolExecutor(max_workers=2)

PROMISE_CATEGORIES = [
    "Employment",
    "Education",
    "Healthcare",
    "Roads and Infrastructure",
    "Electricity",
    "Water Supply",
    "Housing",
    "Agriculture",
    "Farmers' Welfare",
    "Women's Welfare",
    "Youth Development",
    "Industrial Development",
    "Business and Entrepreneurship",
    "Public Transport",
    "Environment",
    "Pollution Control",
    "Safety and Security",
    "Social Welfare",
    "Taxation",
    "Economic Development",
    "Digital Infrastructure",
    "Other",
]

CATEGORY_PROTOTYPES: list[tuple[str, str, list[str]]] = [
    ("Employment", "Employment and Job Creation", ["job", "jobs", "employment", "rozgar", "unemploy", "recruit", "vacancy", "skill", "apprentice", "रोजगार", "नौकरी", "चাকরি", "কর্মসংস্থান"]),
    ("Education", "Education & School Modernization", ["school", "college", "university", "education", "scholarship", "teacher", "student", "textbook", "शिक्षा", "स्कूल", "छात्र", "শিক্ষা", "স্কুল"]),
    ("Healthcare", "Healthcare Access & Hospitals", ["hospital", "clinic", "health", "medical", "doctor", "medicine", "insurance", "ayushman", "स्वास्थ्य", "अस्पताल", "चिकित्सा", "স্বাস্থ্য", "হাসপাতাল"]),
    ("Roads and Infrastructure", "Roads, Highways & Civic Infrastructure", ["road", "highway", "bridge", "flyover", "expressway", "drainage", "infrastructure", "street", "सड़क", "पुल", "রাস্তা", "সেতু"]),
    ("Electricity", "Electricity & Affordable Power", ["electricity", "power", "solar", "unit free", "grid", "बिजली", "सौर", "বিদ্যুৎ"]),
    ("Water Supply", "Clean Drinking Water Supply", ["water", "tap", "jal", "drinking", "pipeline", "irrigation", "पानी", "जल", "পানীয় জল", "জল"]),
    ("Housing", "Affordable Housing & Urban Renewal", ["house", "housing", "home", "awas", "flat", "slum", "आवास", "घर", "বাড়ি", "আবাস"]),
    ("Agriculture", "Agricultural Infrastructure & Irrigation", ["crop", "irrigation", "mandi", "seed", "fertilizer", "harvest", "खेती", "फसल", "सिंचाई", "কৃষি"]),
    ("Farmers' Welfare", "Farmers' Welfare & Income Support", ["farmer", "kisan", "msp", "loan waiver", "किसान", "कर्ज माफी", "কৃষক"]),
    ("Women's Welfare", "Women's Welfare & Financial Empowerment", ["women", "mahila", "girl", "lakshmi", "lakhpati", "maternity", "महिला", "लक्ष्मी", "নারী", "লক্ষ্মী"]),
    ("Youth Development", "Youth Development & Sports", ["youth", "yuva", "sports", "stadium", "startup fellowship", "युवा", "যুব"]),
    ("Industrial Development", "Industrial Development & Manufacturing", ["factory", "industry", "industrial", "manufacturing", "semiconductor", "corridor", "उद्योग", "শিল্প"]),
    ("Business and Entrepreneurship", "MSME, Business & Entrepreneurship", ["msme", "business", "entrepreneur", "startup", "mudra", "credit", "trader", "व्यापार", "ব্যবসা"]),
    ("Public Transport", "Public Transport & Metro Connectivity", ["metro", "bus", "rail", "train", "transport", "airport", "मेट्रो", "परिवहन", "মেট্রো", "পরিবহন"]),
    ("Environment", "Environment & Green Cover", ["forest", "tree", "river", "ganga", "yamuna", "climate", "renewable", "पर्यावरण", "পরিবেশ"]),
    ("Pollution Control", "Air & Water Pollution Control", ["pollution", "aqi", "smog", "clean air", "waste", "garbage", "प्रदूषण", "দূষণ"]),
    ("Safety and Security", "Public Safety, Policing & Law", ["police", "safety", "cctv", "crime", "security", "cyber", "सुरक्षा", "निरাপত্তা"]),
    ("Social Welfare", "Social Welfare & Pensions", ["pension", "ration", "welfare", "senior citizen", "disability", "garib", "पेंशन", "राशन", "পেনশন", "রেশন"]),
    ("Taxation", "Tax Relief & Fiscal Policy", ["tax", "gst", "cess", "exemption", "rebate", "आयकर", "जीएसटी", "टैक्स", "কর ছাড়"]),
    ("Economic Development", "Economic Growth & Price Stability", ["economy", "gdp", "inflation", "price rise", "investment", "अर्थव्यवस्था", "महंगाई", "অর্থনীতি"]),
    ("Digital Infrastructure", "Digital Infrastructure & Broadband", ["digital", "internet", "broadband", "wifi", "5g", "ai hub", "डिजिटल", "ডিজিটাল"]),
]

PROMISE_MARKERS = re.compile(
    r"\b(we will|will create|will provide|will build|will launch|will ensure|will give|will waive|"
    r"will double|will reduce|will establish|will set up|will implement|will expand|will deliver|"
    r"promised to|pledged to|vowed to|committed to|commit to|guarantee|assured|assurance|"
    r"manifesto promises|vows to|promises to|pledges to|quota|reservation|scheme|subsidy|pension)\b|"
    r"(बनाएंगे|देंगे|वादा|गारंटी|शुरू करेंगे|प्रदान करेंगे|মুফ্ত|করব|দেব|দেওয়া হবে|প্রতিশ্রুতি|গ্যারান্টি|তৈরি করব)",
    flags=re.IGNORECASE,
)

CRITICISM_MARKERS = re.compile(
    r"\b(failed to|did not|could not|unable to|broken promise|accused|slammed|criticized|blamed|ignored|"
    r"scam|corrupt|betrayed|never fulfilled|failed government|vote chori|one-on-one debate)\b|"
    r"(विफल|नाकाम|झूठा वादा|नहीं रह पाएंगे|ব্যর্থ|অভিযোগ)",
    flags=re.IGNORECASE,
)

OPINION_MARKERS = re.compile(
    r"\b(is necessary|is essential|is important|important issue|must be addressed|need of the hour|"
    r"should focus|needs attention|vital for)\b|"
    r"(जरूरी है|आवश्यक है|महत्वपूर्ण मुद्दा|প্রয়োজন|গুরুত্বপূর্ণ)",
    flags=re.IGNORECASE,
)

NUM_COMMITMENT_RE = re.compile(
    r"((?:rs\.?|₹)?\s?\d[\d,]*(?:\.\d+)?\s*(?:crore|lakh|lac|million|billion|thousand|k|%|units?|jobs?|vacancies|seats?|rupees|months?|years?|days?))",
    flags=re.IGNORECASE,
)


def classify_statement(text: str) -> dict[str, Any]:
    """
    Distinguish between:
    - actual_promise ("We will create 50,000 new jobs in the state.")
    - opposition_criticism ("The government has failed to create jobs.")
    - opinion ("Road development is necessary.")
    - general_statement ("Employment is an important issue for our country.")
    """
    clean = re.sub(r"\s+", " ", (text or "").strip())
    if len(clean) < 15:
        return {"classification": "general_statement", "strength": "aspirational", "numerical_commitment": None}

    has_promise = bool(PROMISE_MARKERS.search(clean))
    has_criticism = bool(CRITICISM_MARKERS.search(clean))
    has_opinion = bool(OPINION_MARKERS.search(clean))

    if has_criticism and not has_promise:
        classification = "opposition_criticism"
    elif has_promise:
        classification = "actual_promise"
    elif has_opinion:
        classification = "opinion"
    else:
        classification = "general_statement"

    strength = "explicit"
    if re.search(r"\b(if elected|when we form|subject to|conditional)\b", clean, flags=re.I):
        strength = "conditional"
    elif not re.search(r"\b(will|guarantee|pledge|commit|करेंगे|देंगे|করব)\b", clean, flags=re.I):
        strength = "aspirational"

    num_m = NUM_COMMITMENT_RE.search(clean)
    numerical_commitment = num_m.group(1).strip() if num_m else None

    return {
        "classification": classification,
        "strength": strength,
        "numerical_commitment": numerical_commitment,
    }


def categorize_and_theme(text: str) -> tuple[str, str, float]:
    """Map a promise sentence to one of the 22 standardized categories and a canonical theme."""
    lower = text.lower()
    best_cat = "Other"
    best_theme = "General Civic & Governance Commitments"
    best_score = 0.0

    for cat, theme_name, keywords in CATEGORY_PROTOTYPES:
        hits = 0
        for kw in keywords:
            if kw.isascii() and len(kw) <= 4:
                if re.search(rf"\b{re.escape(kw)}\b", lower):
                    hits += 1
            elif kw in lower:
                hits += 1
        if hits > 0:
            score = min(0.98, 0.55 + hits * 0.14)
            if score > best_score:
                best_score = score
                best_cat = cat
                best_theme = theme_name

    # Semantic fallback against existing PromiseTheme rows
    if best_score < 0.6:
        for th in PromiseTheme.query.all():
            sim = SequenceMatcher(None, lower, f"{th.theme_name} {th.normalized_description or ''}".lower()).ratio()
            if sim > best_score and sim >= 0.38:
                best_score = sim
                best_cat = th.category
                best_theme = th.theme_name

    return best_cat, best_theme, round(max(0.55, best_score), 3)


def normalize_promise_text(text: str) -> str:
    clean = re.sub(r"https?://\S+", "", text or "")
    clean = re.sub(r"\s+", " ", clean).strip(" .-\n\t")
    return clean[:500]


def detect_language(text: str) -> str:
    if re.search(r"[\u0900-\u097F]", text or ""):
        return "hi"
    if re.search(r"[\u0980-\u09FF]", text or ""):
        return "bn"
    return "en"


def extract_promises_from_text(
    text: str,
    politician_name: str | None = None,
) -> list[dict[str, Any]]:
    """Split text into sentences and extract ONLY actual commitments (not opinions or criticism)."""
    # Split on sentence punctuation (Latin + Devanagari danda '।' + newline)
    raw_sentences = re.split(r"(?<=[.!?।])\s+|\n+", text or "")
    extracted: list[dict[str, Any]] = []

    for sent in raw_sentences:
        sent = re.sub(r"\s+", " ", sent).strip()
        if len(sent) < 20 or len(sent) > 600:
            continue
        cls = classify_statement(sent)
        if cls["classification"] != "actual_promise":
            continue

        cat, theme_name, sim_score = categorize_and_theme(sent)
        extracted.append(
            {
                "promise_text": sent,
                "normalized_promise": normalize_promise_text(sent),
                "promise_category": cat,
                "theme_name": theme_name,
                "similarity_score": sim_score,
                "commitment_strength": cls["strength"],
                "statement_classification": cls["classification"],
                "numerical_commitment": cls["numerical_commitment"],
                "source_language": detect_language(sent),
            }
        )
    return extracted


def _get_or_create_theme(theme_name: str, category: str) -> PromiseTheme:
    th = PromiseTheme.query.filter(PromiseTheme.theme_name.ilike(theme_name)).first()
    if not th:
        th = PromiseTheme(
            theme_name=theme_name,
            category=category,
            normalized_description=f"Clustered commitments related to {theme_name} ({category}).",
        )
        db.session.add(th)
        db.session.flush()
    return th


def _is_duplicate_speech(politician_id: int | None, candidate_text: str, numerical: str | None) -> bool:
    """
    Detect if another source is quoting/reproducing the exact same speech sentence.
    Retains materially different numerical commitments (e.g. 10,000 vs 100,000 jobs).
    """
    if not politician_id:
        return False
    existing = PoliticalPromise.query.filter_by(politician_id=politician_id).all()
    norm_new = candidate_text.lower().strip()
    for p in existing:
        if (p.numerical_commitment or "") != (numerical or ""):
            continue
        sim = SequenceMatcher(None, norm_new, p.normalized_promise.lower()).ratio()
        if sim >= 0.88:
            return True
    return False


def store_extracted_promise(
    cand: Candidate | None,
    item: dict[str, Any],
    source_name: str,
    source_url: str,
    source_type: str = "news_article",
    source_title: str | None = None,
    publication_date: str | None = None,
    transcript_excerpt: str | None = None,
    timestamp_in_video: str | None = None,
    page_number: str | None = None,
    promise_type: str = "candidate",
    verification_status: str = "secondary_public",
    source_reliability: float = 0.8,
) -> tuple[PoliticalPromise | None, bool]:
    """
    Persist a verified extracted promise with source provenance, theme match,
    and duplicate-URL/speech detection. Returns (promise_or_None, was_skipped_as_duplicate_url).
    """
    url_hash = compute_sha256(f"{source_url}::{item['normalized_promise']}")
    if PromiseSource.query.filter_by(url_hash=url_hash).first():
        return None, True

    c_hash = compute_sha256(f"{cand.id if cand else 0}::{item['normalized_promise']}::{source_url}")
    if PoliticalPromise.query.filter_by(content_hash=c_hash).first():
        return None, True

    is_dup_speech = _is_duplicate_speech(
        cand.id if cand else None, item["normalized_promise"], item.get("numerical_commitment")
    )

    p = PoliticalPromise(
        politician_id=cand.id if cand else None,
        party_id=cand.party_id if cand else None,
        constituency_id=cand.constituency_id if cand else None,
        promise_text=item["promise_text"],
        normalized_promise=item["normalized_promise"],
        promise_category=(item["promise_category"] or "Other")[:75],
        promise_type=(promise_type or "candidate")[:35],
        commitment_strength=(item["commitment_strength"] or "explicit")[:35],
        statement_classification=(item["statement_classification"] or "actual_promise")[:35],
        numerical_commitment=(
            item["numerical_commitment"][:115] if item.get("numerical_commitment") else None
        ),
        promise_date=(publication_date or datetime.now(timezone.utc).strftime("%Y-%m-%d"))[:35],
        geographic_scope=(
            (
                cand.constituency.constituency_name
                if cand and cand.constituency
                else (cand.state if cand else "India")
            )
            or "India"
        )[:115],
        verification_status=(verification_status or "secondary_public")[:35],
        fulfillment_status="not_yet_evaluated",
        authority_responsible=(
            f"{cand.state} / Union Government" if cand else "Public Authority"
        )[:155],
        content_hash=c_hash,
        is_duplicate_speech=is_dup_speech,
    )
    db.session.add(p)
    db.session.flush()

    src = PromiseSource(
        promise_id=p.id,
        source_name=(source_name or "Public Source")[:195],
        source_url=source_url,
        source_type=(source_type or "news_article")[:35],
        source_title=(source_title or source_name or "Public Source")[:295],
        publication_date=(publication_date[:55] if publication_date else None),
        speaker_name=(cand.full_name if cand else "Party Manifesto")[:175],
        transcript_excerpt=transcript_excerpt or item["promise_text"],
        timestamp_in_video=(timestamp_in_video[:35] if timestamp_in_video else None),
        page_number=(page_number[:25] if page_number else None),
        source_language=(item.get("source_language", "en") or "en")[:15],
        source_reliability=source_reliability,
        evidence_confidence=item.get("similarity_score", 0.85),
        url_hash=url_hash,
    )
    db.session.add(src)

    theme = _get_or_create_theme(item["theme_name"], item["promise_category"])
    db.session.add(
        PromiseThemeMatch(
            promise_id=p.id,
            theme_id=theme.id,
            similarity_score=item.get("similarity_score", 0.85),
        )
    )
    db.session.flush()
    return p, False


def recompute_aggregations_for_politician(politician_id: int):
    """
    Recompute PromiseAggregation counts & transparent rankings for a politician.
    Does not count syndicated/duplicate speech copies as independent sources.
    """
    PromiseAggregation.query.filter_by(politician_id=politician_id).delete()

    promises = PoliticalPromise.query.filter(
        PoliticalPromise.politician_id == politician_id,
        PoliticalPromise.verification_status != "rejected",
    ).all()

    grouped: dict[int, list[PoliticalPromise]] = {}
    for p in promises:
        for tm in p.theme_matches:
            grouped.setdefault(tm.theme_id, []).append(p)

    for theme_id, plist in grouped.items():
        independent_urls: set[str] = set()
        distinct_dates: set[str] = set()
        reliabilities: list[float] = []
        dates_sorted: list[str] = []

        non_dup_count = 0
        for p in plist:
            if p.promise_date:
                dates_sorted.append(p.promise_date)
                distinct_dates.add(p.promise_date[:10])
            if not p.is_duplicate_speech:
                non_dup_count += 1
                for s in p.sources:
                    netloc = urlparse(s.source_url).netloc
                    src_key = s.source_name if (not netloc or "news.google.com" in netloc) else netloc
                    independent_urls.add(src_key.lower())
                    reliabilities.append(s.source_reliability)

        dates_sorted.sort()
        mention_count = max(1, non_dup_count)
        ind_src_count = max(1, len(independent_urls))
        date_count = max(1, len(distinct_dates))
        avg_rel = round(sum(reliabilities) / len(reliabilities), 2) if reliabilities else 0.8

        # Transparent deterministic formula
        rank_score = round(ind_src_count * 3.0 + mention_count * 1.5 + date_count * 2.0 + avg_rel, 2)

        db.session.add(
            PromiseAggregation(
                politician_id=politician_id,
                theme_id=theme_id,
                verified_mention_count=mention_count,
                independent_source_count=ind_src_count,
                distinct_date_count=date_count,
                first_mentioned_at=dates_sorted[0] if dates_sorted else None,
                last_mentioned_at=dates_sorted[-1] if dates_sorted else None,
                reporting_period="2019–2026",
                rank_score=rank_score,
                rank_breakdown={
                    "formula": "independent_sources*3 + unique_mentions*1.5 + distinct_dates*2 + avg_reliability",
                    "independent_sources": ind_src_count,
                    "unique_mentions": mention_count,
                    "distinct_dates": date_count,
                    "avg_reliability": avg_rel,
                },
            )
        )
    db.session.commit()


def _extract_youtube_id(url: str) -> str | None:
    parsed = urlparse(url)
    if "youtu.be" in parsed.netloc:
        return parsed.path.lstrip("/")
    if "youtube.com" in parsed.netloc:
        qs = parse_qs(parsed.query)
        if qs.get("v"):
            return qs["v"][0]
    return None


def ingest_url_or_text_for_promises(
    cand: Candidate | None,
    source_url: str,
    source_name: str,
    source_type: str = "news_article",
    raw_text: str | None = None,
    promise_type: str = "candidate",
    publication_date: str | None = None,
    pdf_bytes: bytes | None = None,
    timestamp_in_video: str | None = None,
) -> dict[str, int]:
    """Process a news article URL, YouTube video transcript, manifesto PDF, or direct text."""
    discovered = 1
    extracted_count = 0
    duplicates_skipped = 0
    videos_processed = 0

    if pdf_bytes:
        reader = PdfReader(io.BytesIO(pdf_bytes))
        for page_idx, page in enumerate(reader.pages[:30], start=1):
            p_text = page.extract_text() or ""
            for item in extract_promises_from_text(p_text, cand.full_name if cand else None):
                _, skipped = store_extracted_promise(
                    cand=cand,
                    item=item,
                    source_name=source_name,
                    source_url=source_url,
                    source_type="manifesto",
                    source_title=source_name,
                    publication_date=publication_date,
                    page_number=str(page_idx),
                    promise_type=promise_type,
                    verification_status="verified_official" if promise_type == "party_manifesto" else "secondary_public",
                    source_reliability=0.95,
                )
                if skipped:
                    duplicates_skipped += 1
                else:
                    extracted_count += 1
    else:
        text_blocks: list[tuple[str, str | None]] = []
        yt_id = _extract_youtube_id(source_url) if source_url else None
        if yt_id and YouTubeTranscriptApi is not None and not raw_text:
            try:
                api = YouTubeTranscriptApi()
                transcript = api.fetch(yt_id, languages=["en", "hi", "bn"])
                videos_processed = 1
                # Chunk every ~6 captions into a coherent passage with video timestamp
                buf: list[str] = []
                start_ts: str | None = None
                for entry in transcript:
                    txt = getattr(entry, "text", "") or (entry.get("text", "") if isinstance(entry, dict) else "")
                    st = getattr(entry, "start", 0) if not isinstance(entry, dict) else entry.get("start", 0)
                    if start_ts is None:
                        mins, secs = divmod(int(st), 60)
                        start_ts = f"{mins:02d}:{secs:02d}"
                    buf.append(txt)
                    if len(buf) >= 5:
                        text_blocks.append((" ".join(buf), start_ts))
                        buf = []
                        start_ts = None
                if buf:
                    text_blocks.append((" ".join(buf), start_ts))
            except Exception:
                pass

        if not text_blocks and not raw_text and source_url.startswith("http"):
            try:
                resp = requests.get(source_url, headers=HEADERS, timeout=7)
                if resp.status_code == 200:
                    soup = BeautifulSoup(resp.text, "html.parser")
                    for tag in soup(["script", "style", "nav", "footer"]):
                        tag.decompose()
                    article_text = " ".join(p.get_text(" ", strip=True) for p in soup.find_all("p"))
                    if article_text:
                        text_blocks.append((article_text, None))
            except requests.RequestException:
                pass

        if raw_text:
            text_blocks.append((raw_text, timestamp_in_video))

        for block_text, vid_ts in text_blocks:
            for item in extract_promises_from_text(block_text, cand.full_name if cand else None):
                _, skipped = store_extracted_promise(
                    cand=cand,
                    item=item,
                    source_name=source_name,
                    source_url=source_url,
                    source_type="video_transcript" if vid_ts else source_type,
                    source_title=source_name,
                    publication_date=publication_date,
                    transcript_excerpt=item["promise_text"],
                    timestamp_in_video=vid_ts,
                    promise_type=promise_type,
                )
                if skipped:
                    duplicates_skipped += 1
                else:
                    extracted_count += 1

    db.session.commit()
    if cand:
        recompute_aggregations_for_politician(cand.id)

    return {
        "sources_discovered": discovered,
        "videos_processed": videos_processed,
        "promises_extracted": extracted_count,
        "duplicates_skipped": duplicates_skipped,
    }


def _discover_news_rss_items(politician_name: str, constituency: str | None = None) -> list[dict[str, str]]:
    """Query Google News RSS across English & Hindi/Bengali queries for political promises & speeches."""
    queries = [
        (f'"{politician_name}" (promise OR promises OR pledge OR scheme OR manifesto OR "will create" OR "will provide") India', "en-IN", "en"),
        (f'"{politician_name}" (वादा OR गारंटी OR घोषणा) India', "hi", "hi"),
    ]
    if constituency:
        queries.append((f'"{politician_name}" "{constituency}" (promise OR speech OR rally)', "en-IN", "en"))

    items: list[dict[str, str]] = []
    seen_links: set[str] = set()

    for q, hl, lang_code in queries:
        rss_url = f"https://news.google.com/rss/search?q={quote_plus(q)}&hl={hl}&gl=IN&ceid=IN:{lang_code}"
        try:
            resp = requests.get(rss_url, headers=HEADERS, timeout=7)
            if resp.status_code != 200:
                continue
            root = ET.fromstring(resp.content)
            for item in root.findall(".//item")[:8]:
                title = (item.findtext("title") or "").strip()
                link = (item.findtext("link") or "").strip()
                pub_date = (item.findtext("pubDate") or "").strip()
                src_el = item.find("source")
                publisher = src_el.text.strip() if src_el is not None and src_el.text else "News Report"
                desc_html = item.findtext("description") or ""
                desc_clean = BeautifulSoup(desc_html, "html.parser").get_text(" ", strip=True)
                clean_title = re.sub(rf"\s*-\s*{re.escape(publisher)}$", "", title).strip()
                # Avoid duplicating headline when RSS description just repeats headline
                excerpt = clean_title
                if desc_clean and SequenceMatcher(None, clean_title.lower(), desc_clean.lower()).ratio() < 0.7:
                    excerpt = f"{clean_title}. {desc_clean}"
                if link and link not in seen_links:
                    seen_links.add(link)
                    items.append(
                        {
                            "title": clean_title,
                            "link": link,
                            "pub_date": pub_date[:16] if pub_date else "",
                            "publisher": publisher,
                            "excerpt": excerpt,
                            "language": lang_code,
                        }
                    )
        except Exception:
            continue

    return items


def research_politician_promises(cand: Candidate) -> dict[str, int]:
    """Run automated multi-source promise discovery for a politician across RSS news & Wikipedia."""
    rss_items = _discover_news_rss_items(
        cand.full_name, cand.constituency.constituency_name if cand.constituency else None
    )
    extracted = 0
    skipped = 0

    for item in rss_items:
        # Check RSS headline + excerpt directly for verifiable forward commitments
        promises = extract_promises_from_text(item["excerpt"], cand.full_name)
        for p_item in promises:
            try:
                _, was_dup = store_extracted_promise(
                    cand=cand,
                    item=p_item,
                    source_name=item["publisher"],
                    source_url=item["link"],
                    source_type="news_article",
                    source_title=item["title"],
                    publication_date=item["pub_date"] or None,
                    transcript_excerpt=item["excerpt"][:450],
                    promise_type="candidate",
                    verification_status="secondary_public",
                    source_reliability=0.78,
                )
                if was_dup:
                    skipped += 1
                else:
                    extracted += 1
            except Exception:
                db.session.rollback()

    # Also inspect candidate Wikipedia biography/initiatives if available
    if cand.biography:
        for p_item in extract_promises_from_text(cand.biography, cand.full_name):
            wiki_src = next((s.source_url for s in cand.sources if "wikipedia" in s.source_url.lower()), "https://en.wikipedia.org/")
            _, was_dup = store_extracted_promise(
                cand=cand,
                item=p_item,
                source_name="Wikipedia Public Record Summary",
                source_url=wiki_src,
                source_type="speech",
                source_title=f"{cand.full_name} — Public Initiatives",
                promise_type="candidate",
                verification_status="secondary_public",
                source_reliability=0.82,
            )
            if was_dup:
                skipped += 1
            else:
                extracted += 1

    db.session.commit()
    recompute_aggregations_for_politician(cand.id)
    return {
        "sources_discovered": len(rss_items),
        "videos_processed": 0,
        "promises_extracted": extracted,
        "duplicates_skipped": skipped,
    }


def run_promise_research_job(app, job_id: int):
    with app.app_context():
        job = db.session.get(PromiseResearchJob, job_id)
        if not job:
            return
        job.status = "running"
        db.session.commit()

        try:
            targets: list[Candidate] = []
            if job.job_scope == "politician" and job.target_id:
                c = db.session.get(Candidate, job.target_id)
                if c:
                    targets = [c]
            elif job.job_scope == "constituency" and job.target_id:
                targets = Candidate.query.filter_by(constituency_id=job.target_id).all()
            else:
                targets = Candidate.query.limit(10).all()

            tot_src = tot_vid = tot_ext = tot_dup = 0
            for cand in targets:
                res = research_politician_promises(cand)
                tot_src += res["sources_discovered"]
                tot_vid += res["videos_processed"]
                tot_ext += res["promises_extracted"]
                tot_dup += res["duplicates_skipped"]

            job.sources_discovered = tot_src
            job.videos_processed = tot_vid
            job.promises_extracted = tot_ext
            job.duplicates_skipped = tot_dup
            job.status = "completed"
            job.completed_at = datetime.now(timezone.utc)
            db.session.commit()
        except Exception as exc:
            job.status = "failed"
            job.error_message = str(exc)
            job.completed_at = datetime.now(timezone.utc)
            db.session.commit()


def enqueue_promise_research(
    app,
    job_scope: str,
    target_id: int | None,
    target_label: str,
    async_exec: bool = True,
) -> PromiseResearchJob:
    job = PromiseResearchJob(
        job_scope=job_scope,
        target_id=target_id,
        target_label=target_label,
        status="queued",
    )
    db.session.add(job)
    db.session.commit()
    if async_exec:
        _RESEARCH_EXECUTOR.submit(run_promise_research_job, app, job.id)
    else:
        run_promise_research_job(app, job.id)
    return job


def get_constituency_common_promises(constituency_id: int | None) -> dict[str, Any]:
    """Level B Intelligence: Common promise themes made across candidates in a constituency."""
    if not constituency_id:
        return {"constituency": None, "total_candidates": 0, "common_themes": []}

    const_obj = db.session.get(Constituency, constituency_id)
    cands = Candidate.query.filter_by(constituency_id=constituency_id).all()
    cand_ids = {c.id for c in cands}
    if not cand_ids:
        return {
            "constituency": const_obj.to_dict() if const_obj else None,
            "total_candidates": 0,
            "common_themes": [],
        }

    aggs = PromiseAggregation.query.filter(PromiseAggregation.politician_id.in_(cand_ids)).all()
    theme_speakers: dict[int, set[int]] = {}
    theme_meta: dict[int, PromiseTheme] = {}
    for ag in aggs:
        theme_speakers.setdefault(ag.theme_id, set()).add(ag.politician_id)
        if ag.theme:
            theme_meta[ag.theme_id] = ag.theme

    common = []
    for tid, speakers in theme_speakers.items():
        th = theme_meta.get(tid)
        if not th:
            continue
        common.append(
            {
                "theme_id": tid,
                "theme_name": th.theme_name,
                "category": th.category,
                "candidate_count": len(speakers),
                "total_candidates": len(cands),
                "summary": f"Mentioned by {len(speakers)} out of {len(cands)} candidates in {const_obj.constituency_name if const_obj else 'constituency'}",
            }
        )
    common.sort(key=lambda x: x["candidate_count"], reverse=True)
    return {
        "constituency": const_obj.to_dict() if const_obj else None,
        "total_candidates": len(cands),
        "common_themes": common,
    }


def get_politician_promise_intelligence(candidate_id: int) -> dict[str, Any]:
    """Level A + B Intelligence payload for a candidate's Report Card."""
    cand = db.session.get(Candidate, candidate_id)
    if not cand:
        return {}

    recompute_aggregations_for_politician(cand.id)
    aggs = (
        PromiseAggregation.query.filter_by(politician_id=cand.id)
        .order_by(PromiseAggregation.rank_score.desc())
        .all()
    )

    all_promises = (
        PoliticalPromise.query.filter(
            PoliticalPromise.politician_id == cand.id,
            PoliticalPromise.verification_status != "rejected",
        )
        .order_by(PoliticalPromise.promise_date.desc(), PoliticalPromise.id.desc())
        .all()
    )

    candidate_promises = [p.to_dict() for p in all_promises if p.promise_type == "candidate"]
    manifesto_promises = [p.to_dict() for p in all_promises if p.promise_type == "party_manifesto"]

    # Also include party-level manifesto promises for cand.party_id if separate
    if cand.party_id:
        party_only = PoliticalPromise.query.filter(
            PoliticalPromise.party_id == cand.party_id,
            PoliticalPromise.politician_id.is_(None),
            PoliticalPromise.promise_type == "party_manifesto",
            PoliticalPromise.verification_status != "rejected",
        ).all()
        manifesto_promises.extend(p.to_dict() for p in party_only)

    common_const = get_constituency_common_promises(cand.constituency_id)

    # Map sources to each theme for repeated promises view
    repeated_themes = []
    for ag in aggs:
        theme_promises = [
            p for p in all_promises if any(tm.theme_id == ag.theme_id for tm in p.theme_matches)
        ]
        sources_list = []
        seen_urls: set[str] = set()
        for tp in theme_promises:
            for s in tp.sources:
                if s.source_url not in seen_urls:
                    seen_urls.add(s.source_url)
                    sources_list.append(s.to_dict())
        repeated_themes.append({**ag.to_dict(), "sources": sources_list[:6]})

    return {
        "candidate_id": cand.id,
        "repeated_promises": repeated_themes,
        "candidate_promises": candidate_promises,
        "manifesto_commitments": manifesto_promises,
        "common_constituency_promises": common_const,
        "timeline": [
            {
                "id": p.id,
                "date": p.promise_date,
                "category": p.promise_category,
                "promise_text": p.promise_text,
                "promise_type": p.promise_type,
                "fulfillment_status": p.fulfillment_status,
                "source_url": p.sources[0].source_url if p.sources else None,
                "source_name": p.sources[0].source_name if p.sources else None,
            }
            for p in all_promises
        ],
    }
