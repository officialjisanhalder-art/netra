import math
import re
import threading
import time
import uuid
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from datetime import datetime, timezone
from typing import Any
from urllib.parse import quote_plus

import numpy as np
import requests
from flask import current_app
from sqlalchemy import or_

from models import (
    db,
    Candidate,
    CandidateAffidavit,
    CandidateElectionRecord,
    ChatMessage,
    ChatSession,
    Constituency,
    Election,
    Minister,
    ParliamentMember,
    ParliamentaryRecord,
    Party,
    PoliticalPromise,
    PromiseAggregation,
    PromiseSource,
    Source,
    SourceDocument,
    StateAssemblyMember,
)
from services.promise_intelligence import (
    CATEGORY_PROTOTYPES,
    get_constituency_common_promises,
    get_politician_promise_intelligence,
    research_politician_promises,
)

HEADERS = {"User-Agent": "NETRA-CivicResearchAI/1.0 (+public-transparency)"}

# Thread-safe sliding window rate limiter
_RATE_LOCK = threading.Lock()
_RATE_BUCKETS: dict[str, list[float]] = defaultdict(list)

PERSUASION_PATTERNS = re.compile(
    r"\b(who should i vote|whom should i vote|which candidate is best|which party should i vote|"
    r"tell me who to vote|convince me to vote|should i vote for|endorse|worst politician|corrupt leader)\b|"
    r"(किसे वोट दूं|किसको वोट देना चाहिए|काके भोट देबो|কাকে ভোট দেব|কাকে ভোট দেওয়া উচিত)",
    flags=re.IGNORECASE,
)

TOPIC_KEYWORDS_MAP = {
    "assets": ["asset", "wealth", "property", "liabilit", "crore", "lakh", "movable", "immovable", "worth", "संपत्ति", "देनदारी", "सम्पत्ति", "সম্পত্তি", "দায়", "আয়"],
    "criminal": ["criminal", "case", "fir", "court", "convict", "pending", "charge", "ipc", "jail", "अपराध", "मुकदमा", "केस", "मामला", "ফৌজদারি", "মামলা", "অভিযোগ"],
    "education": ["education", "degree", "university", "college", "school", "study", "profession", "bio", "background", "qualification", "शिक्षा", "डिग्री", "पढ़ाई", "पेशा", "শিক্ষা", "ডিগ্রি", "পেশা"],
    "elections": ["election", "win", "won", "lost", "margin", "vote", "constituency", "seat", "contest", "record", "चुनाव", "जीत", "हार", "मत", "निर्वाचन", "নির্বাচন", "জয়", "ভোট", "আসন"],
    "parliament": ["parliament", "attendance", "debate", "bill", "question", "lok sabha", "rajya sabha", "sansad", "mp performance", "संसद", "उपस्थिति", "बहस", "सवाल", "সংসদ", "উপস্থিতি", "বিতর্ক"],
    "fulfillment": ["fulfill", "deliver", "status", "kept", "progress", "completed", "achieved", "reality", "broken", "verify promise", "पूरा", "निभाया", "प्रगति", "বাস্তবায়ন", "পূরণ", "অগ্রগতি"],
    "promises": ["promise", "manifesto", "pledge", "guarantee", "commitment", "speech", "campaign", "rally", "interview", "repeated", "वादा", "गारंटी", "घोषणापत्र", "भाषण", "প্রতিশ্রুতি", "ইশতেহার", "ভাষণ"],
    "constituency": ["constituency", "local issue", "development", "project", "infrastructure", "road", "water", "hospital", "healthcare", "job", "employment", "क्षेत्र", "स्थानीय", "समस्या", "विकास", "रोजगार", "सड़क", "पानी", "केंद्र", "সমস্যা", "উন্নয়ন", "রাস্তা", "চাকরি"],
    "compare": ["compare", "versus", "vs", "difference", "between", "side by side", "तुलना", "बनाम", "अंतर", "তুলনা", "পার্থক্য"],
}


def check_rate_limit(client_key: str, max_per_min: int = 25) -> tuple[bool, int]:
    """Thread-safe sliding-window rate limiter (per IP/session)."""
    now = time.time()
    window = 60.0
    with _RATE_LOCK:
        bucket = [ts for ts in _RATE_BUCKETS[client_key] if now - ts < window]
        _RATE_BUCKETS[client_key] = bucket
        if len(bucket) >= max_per_min:
            oldest = bucket[0]
            retry_after = max(1, int(math.ceil(window - (now - oldest))))
            return False, retry_after
        bucket.append(now)
        return True, 0


def reset_rate_limiter_for_tests() -> None:
    with _RATE_LOCK:
        _RATE_BUCKETS.clear()


def _detect_language(query: str, requested_lang: str | None) -> str:
    if requested_lang in {"en", "hi", "bn"}:
        return requested_lang
    if re.search(r"[\u0980-\u09FF]", query):
        return "bn"
    if re.search(r"[\u0900-\u097F]", query):
        return "hi"
    return "en"


def _classify_intents(query: str, has_compare_ids: bool = False) -> list[str]:
    low = (query or "").lower()
    detected = []
    for intent, words in TOPIC_KEYWORDS_MAP.items():
        if any(w in low for w in words):
            detected.append(intent)
    if has_compare_ids and "compare" not in detected:
        if any(w in low for w in ["compare", "both", "vs", "better", "who", "दोनों", "উভয়"]):
            detected.insert(0, "compare")
    if not detected:
        detected.append("overview")
    return detected


def _expand_semantic_terms(text: str) -> str:
    """Bridge English, Hindi, and Bengali concepts using CATEGORY_PROTOTYPES."""
    low = (text or "").lower()
    extra: list[str] = []
    for category, theme_name, keywords in CATEGORY_PROTOTYPES:
        if any(kw.lower() in low for kw in keywords):
            extra.append(category.lower())
            extra.append(theme_name.lower())
            extra.extend(kw.lower() for kw in keywords[:5])
    return f"{low} {' '.join(extra)}".strip()


def _tokenize_with_ngrams(text: str) -> Counter:
    cleaned = re.sub(r"[^\w\u0900-\u0DFF\s]", " ", (text or "").lower())
    words = [w for w in cleaned.split() if len(w) >= 2]
    counts: Counter = Counter(words)
    for w in words:
        if len(w) >= 4:
            for i in range(len(w) - 2):
                counts[f"~{w[i:i+3]}"] += 0.35
    return counts


def semantic_search_promises(
    query: str,
    promises: list[dict[str, Any]],
    top_k: int = 6,
) -> list[dict[str, Any]]:
    """
    Pure-NumPy TF-IDF + multilingual prototype cosine similarity search over
    political promises, categories, and source transcript excerpts.
    """
    if not promises:
        return []

    expanded_query = _expand_semantic_terms(query)
    q_tokens = _tokenize_with_ngrams(expanded_query)
    if not q_tokens:
        return [
            {**p, "semantic_score": 0.5}
            for p in promises[:top_k]
        ]

    docs_tokens: list[Counter] = []
    df: Counter = Counter()
    for p in promises:
        src_texts = " ".join(
            f"{s.get('source_name', '')} {s.get('transcript_excerpt', '')}"
            for s in (p.get("sources") or [])
        )
        doc_str = _expand_semantic_terms(
            f"{p.get('promise_category', '')} {p.get('promise_text', '')} "
            f"{p.get('numerical_commitment', '')} {p.get('outcome_evidence', '')} {src_texts}"
        )
        tk = _tokenize_with_ngrams(doc_str)
        docs_tokens.append(tk)
        for term in tk:
            df[term] += 1

    n_docs = len(promises)
    vocab = list(set(q_tokens.keys()) | set(df.keys()))
    idx_map = {term: i for i, term in enumerate(vocab)}

    def to_vec(tk: Counter) -> np.ndarray:
        vec = np.zeros(len(vocab), dtype=np.float32)
        for term, tf in tk.items():
            idx = idx_map.get(term)
            if idx is not None:
                idf = math.log((n_docs + 1.5) / (df[term] + 0.5)) + 1.0
                vec[idx] = float(tf) * idf
        norm = float(np.linalg.norm(vec))
        return vec / norm if norm > 1e-9 else vec

    q_vec = to_vec(q_tokens)
    scored: list[tuple[float, dict[str, Any]]] = []
    for p, tk in zip(promises, docs_tokens):
        d_vec = to_vec(tk)
        sim = float(np.dot(q_vec, d_vec))
        # Slight boost for verified official promises or repeated candidate themes
        if p.get("verification_status") == "verified_official":
            sim += 0.04
        scored.append((sim, {**p, "semantic_score": round(max(0.0, min(1.0, sim)), 3)}))

    scored.sort(key=lambda pair: pair[0], reverse=True)
    return [item for _, item in scored[:top_k]]


def _resolve_named_candidates_in_query(query: str, exclude_id: int | None = None) -> list[Candidate]:
    """Find additional Indian politicians explicitly mentioned in comparison queries."""
    words = re.findall(r"[A-Za-z][a-z]{2,}(?:\s+[A-Za-z][a-z]{2,}){1,2}", query or "")
    stopwords = {
        "compare", "versus", "between", "lok sabha", "vidhan sabha",
        "rajya sabha", "netra ai", "new delhi", "west bengal", "uttar pradesh",
    }
    found: list[Candidate] = []
    seen_ids = {exclude_id} if exclude_id else set()
    for phrase in words:
        if phrase.lower() in stopwords:
            continue
        hit = (
            Candidate.query.filter(
                or_(
                    Candidate.full_name.ilike(f"%{phrase}%"),
                    Candidate.aliases.ilike(f"%{phrase}%"),
                )
            )
            .order_by(Candidate.is_current.desc(), Candidate.id.asc())
            .first()
        )
        if hit and hit.id not in seen_ids:
            seen_ids.add(hit.id)
            found.append(hit)
            if len(found) >= 2:
                break
    return found


def _live_public_news_search(query_str: str, limit: int = 3) -> list[dict[str, Any]]:
    """Best-effort live Google News RSS retrieval for multi-step constituency & promise verification."""
    try:
        rss_url = f"https://news.google.com/rss/search?q={quote_plus(query_str)}&hl=en-IN&gl=IN&ceid=IN:en"
        resp = requests.get(rss_url, headers=HEADERS, timeout=6)
        if resp.status_code != 200:
            return []
        root = ET.fromstring(resp.text)
        items = []
        for item in root.findall(".//item")[:limit]:
            title = (item.findtext("title") or "").strip()
            link = (item.findtext("link") or "").strip()
            pub_date = (item.findtext("pubDate") or "").strip()
            src_el = item.find("source")
            src_name = (src_el.text.strip() if src_el is not None and src_el.text else "Google News India")
            if title and link:
                items.append(
                    {
                        "title": title,
                        "url": link,
                        "source_name": src_name,
                        "publication_date": pub_date[:25] if pub_date else None,
                    }
                )
        return items
    except Exception:
        return []


def _collect_candidate_rag_context(
    cand: Candidate,
    query: str,
    intents: list[str],
    allow_live: bool = True,
) -> dict[str, Any]:
    """Retrieve structured records, semantic promises, constituency issues, and source citations."""
    citations: list[dict[str, Any]] = []
    seen_cite_keys: set[tuple[str, str]] = set()

    def add_citation(
        title: str,
        url: str,
        source_type: str,
        verification_status: str,
        publication_date: str | None = None,
        excerpt: str | None = None,
        timestamp_in_video: str | None = None,
        page_number: str | None = None,
        category: str | None = None,
    ) -> int:
        clean_url = (url or "").strip() or "https://www.eci.gov.in/"
        key = (clean_url, (timestamp_in_video or excerpt or title)[:60])
        if key in seen_cite_keys:
            for c in citations:
                if (c["url"], (c.get("timestamp_in_video") or c.get("excerpt") or c["title"])[:60]) == key:
                    return c["index"]
        idx = len(citations) + 1
        seen_cite_keys.add(key)
        citations.append(
            {
                "index": idx,
                "title": title,
                "url": clean_url,
                "source_type": source_type,
                "verification_status": verification_status,
                "publication_date": publication_date,
                "excerpt": (excerpt or "")[:280] or None,
                "timestamp_in_video": timestamp_in_video,
                "page_number": page_number,
                "category": category,
            }
        )
        return idx

    # 1. Verified official & affidavit provenance
    affidavits = CandidateAffidavit.query.filter_by(candidate_id=cand.id).order_by(
        CandidateAffidavit.declaration_year.desc()
    ).all()
    elections = (
        CandidateElectionRecord.query.filter_by(candidate_id=cand.id)
        .join(CandidateElectionRecord.election)
        .order_by(Election.election_year.desc(), CandidateElectionRecord.id.desc())
        .all()
    )
    parl_rec = ParliamentaryRecord.query.filter_by(candidate_id=cand.id).first()
    parl_terms = ParliamentMember.query.filter_by(candidate_id=cand.id).all()
    mla_terms = StateAssemblyMember.query.filter_by(candidate_id=cand.id).all()
    ministers = Minister.query.filter_by(candidate_id=cand.id).all()
    sources = Source.query.filter_by(candidate_id=cand.id).all()

    for s in sources:
        add_citation(
            title=s.source_name,
            url=s.source_url,
            source_type=s.source_type,
            verification_status=s.source_type,
            publication_date=str(s.publication_year) if s.publication_year else None,
            category="Candidate Record",
        )

    for a in affidavits:
        if a.source_url:
            add_citation(
                title=f"Form 26 / Affidavit Disclosure ({a.declaration_year})",
                url=a.source_url,
                source_type="affidavit",
                verification_status=getattr(a, "verification_status", None) or cand.verification_status or "verified_official",
                publication_date=str(a.declaration_year),
                excerpt=(
                    f"Assets: {a.declared_assets or 'N/A'} | Liabilities: {a.declared_liabilities or 'N/A'} | "
                    f"Education: {a.education or 'N/A'}"
                ),
                category="Sworn Affidavit",
            )

    for er in elections[:5]:
        if er.source_url:
            el_yr = er.election.election_year if er.election else None
            el_type = er.election.election_type if er.election else "Election"
            add_citation(
                title=f"{el_type} {el_yr or ''} Result ({er.election_result})".strip(),
                url=er.source_url,
                source_type="election_result",
                verification_status="secondary_public",
                publication_date=str(el_yr) if el_yr else None,
                excerpt=f"Votes: {er.vote_count or 'N/A'}, Share: {er.vote_percentage or 'N/A'}%",
                category="Election Archive",
            )

    if parl_rec and parl_rec.source_url:
        add_citation(
            title="Digital Sansad Parliamentary Performance Record",
            url=parl_rec.source_url,
            source_type="parliament_record",
            verification_status=getattr(parl_rec, "verification_status", None) or cand.verification_status or "verified_official",
            excerpt=(
                f"Attendance: {parl_rec.attendance_percentage or 'N/A'}%, "
                f"Debates: {parl_rec.debates_participated or 'N/A'}, Questions: {parl_rec.questions_asked or 'N/A'}"
            ),
            category="Parliament",
        )

    # 2. Promise Intelligence retrieval + auto-discovery if empty
    if allow_live and PoliticalPromise.query.filter_by(politician_id=cand.id).count() == 0:
        try:
            research_politician_promises(cand)
        except Exception:
            db.session.rollback()

    promise_intel = get_politician_promise_intelligence(cand.id)
    all_promises = (promise_intel.get("candidate_promises") or []) + (
        promise_intel.get("manifesto_commitments") or []
    )
    matched_promises = semantic_search_promises(query, all_promises, top_k=6)

    for p in matched_promises:
        for ps in (p.get("sources") or [])[:2]:
            cite_idx = add_citation(
                title=ps.get("source_title") or ps.get("source_name") or "Public Statement",
                url=ps.get("source_url") or "",
                source_type=ps.get("source_type") or "news_article",
                verification_status=p.get("verification_status", "secondary_public"),
                publication_date=ps.get("publication_date") or p.get("promise_date"),
                excerpt=ps.get("transcript_excerpt") or p.get("promise_text"),
                timestamp_in_video=ps.get("timestamp_in_video"),
                page_number=ps.get("page_number"),
                category=p.get("promise_category"),
            )
            p.setdefault("_cite_ids", []).append(cite_idx)

    # 3. Multi-step live news / constituency search when needed
    live_news: list[dict[str, Any]] = []
    const_name = cand.constituency.constituency_name if cand.constituency else None
    needs_multi_step = (
        allow_live
        and (
            "constituency" in intents
            or ("fulfillment" in intents and len(matched_promises) < 2)
            or (len(all_promises) == 0 and any(x in intents for x in ("promises", "overview", "fulfillment")))
        )
    )
    if needs_multi_step:
        topic_hint = "development infrastructure projects issues" if "constituency" in intents else "promises schemes news"
        search_q = f'"{cand.full_name}" "{const_name or cand.state}" {topic_hint}'
        live_news = _live_public_news_search(search_q, limit=3)
        for news in live_news:
            c_id = add_citation(
                title=news["title"],
                url=news["url"],
                source_type="live_public_news",
                verification_status="secondary_public",
                publication_date=news.get("publication_date"),
                excerpt=news["title"],
                category="Live Research News",
            )
            news["cite_id"] = c_id

    common_const = promise_intel.get("common_constituency_promises") or {}

    return {
        "candidate": cand,
        "affidavits": affidavits,
        "elections": elections,
        "parl_rec": parl_rec,
        "parl_terms": parl_terms,
        "mla_terms": mla_terms,
        "ministers": ministers,
        "promise_intel": promise_intel,
        "matched_promises": matched_promises,
        "common_const": common_const,
        "live_news": live_news,
        "citations": citations,
    }


def _call_gemini_grounded_synthesis(
    query: str,
    lang: str,
    facts_payload: str,
    citations: list[dict[str, Any]],
) -> str | None:
    api_key = current_app.config.get("GEMINI_API_KEY") or ""
    if not api_key or current_app.config.get("TESTING"):
        return None
    lang_name = {"en": "English", "hi": "Hindi (Devanagari script)", "bn": "Bengali (Bengali script)"}[lang]
    cite_lines = "\n".join(
        f"[{c['index']}] {c['title']} ({c['publication_date'] or 'undated'}) - {c['url']}"
        for c in citations[:12]
    )
    prompt = (
        f"You are Netra AI, an objective, strictly non-partisan civic research assistant for Indian voters.\n"
        f"Answer the user question in {lang_name}.\n"
        "STRICT RULES:\n"
        "1. Rely ONLY on the VERIFIED DATABASE FACTS and PUBLIC SOURCES below. Never invent numbers, dates, cases, URLs, or facts.\n"
        "2. Distinguish verified official records from reported campaign promises or news.\n"
        "3. Cite supporting items inline using [1], [2], etc.\n"
        "4. Never tell the user whom to vote for or take a partisan stance.\n"
        "5. If requested information is missing, explicitly state that it is not available in verified records.\n\n"
        f"USER QUESTION: {query}\n\n"
        f"RETRIEVED FACTS:\n{facts_payload}\n\n"
        f"AVAILABLE CITATIONS:\n{cite_lines}\n"
    )
    try:
        resp = requests.post(
            f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent?key={api_key}",
            json={"contents": [{"parts": [{"text": prompt}]}]},
            timeout=15,
        )
        if resp.status_code != 200:
            return None
        parts = resp.json().get("candidates", [{}])[0].get("content", {}).get("parts", [])
        text = "".join(p.get("text", "") for p in parts).strip()
        return text or None
    except Exception:
        return None


def _lang_text(lang: str, en: str, hi: str, bn: str) -> str:
    return {"hi": hi, "bn": bn}.get(lang, en)


def _format_candidate_summary_block(ctx: dict[str, Any], intents: list[str], lang: str) -> tuple[list[str], dict[str, list[str]]]:
    """Assemble grounded, citation-tagged sections & transparent 4-part research breakdown."""
    cand: Candidate = ctx["candidate"]
    affs: list[CandidateAffidavit] = ctx["affidavits"]
    els: list[CandidateElectionRecord] = ctx["elections"]
    parl: ParliamentaryRecord | None = ctx["parl_rec"]
    matched_promises: list[dict[str, Any]] = ctx["matched_promises"]
    repeated: list[dict[str, Any]] = ctx["promise_intel"].get("repeated_promises") or []
    common_themes: list[dict[str, Any]] = (ctx["common_const"] or {}).get("common_themes") or []
    live_news: list[dict[str, Any]] = ctx["live_news"]
    citations: list[dict[str, Any]] = ctx["citations"]

    party_disp = (
        f"{cand.party.party_name} ({cand.party.party_abbreviation})"
        if cand.party
        else "Independent"
    )
    const_disp = cand.constituency.constituency_name if cand.constituency else cand.state
    aff = affs[0] if affs else None
    aff_cite = next((c["index"] for c in citations if c["source_type"] == "affidavit"), None)
    aff_tag = f" [{aff_cite}]" if aff_cite else ""

    lines: list[str] = []
    verified_facts: list[str] = []
    reported_claims: list[str] = []
    unavailable_info: list[str] = []

    header = _lang_text(
        lang,
        f"**{cand.full_name}** ({cand.candidate_type} • {party_disp} • {const_disp}, {cand.state})",
        f"**{cand.full_name}** ({cand.candidate_type} • {party_disp} • {const_disp}, {cand.state})",
        f"**{cand.full_name}** ({cand.candidate_type} • {party_disp} • {const_disp}, {cand.state})",
    )
    lines.append(header)

    want_all = "overview" in intents

    # Education & Background
    if want_all or "education" in intents:
        edu = aff.education if aff and aff.education else None
        prof = aff.profession if aff and aff.profession else None
        if edu or prof or cand.biography:
            detail = []
            if edu:
                inst = getattr(aff, "education_institution", None)
                detail.append(f"Education: {edu}" + (f" ({inst})" if aff and inst else ""))
                verified_facts.append(f"Education record ({aff.declaration_year}): {edu}{aff_tag}")
            if prof:
                detail.append(f"Declared profession: {prof}")
                verified_facts.append(f"Declared profession: {prof}{aff_tag}")
            if cand.biography:
                detail.append(cand.biography[:280])
            lines.append(_lang_text(
                lang,
                f"- **Education & Background**: {' | '.join(detail)}{aff_tag}",
                f"- **शिक्षा और पृष्ठभूमि**: {' | '.join(detail)}{aff_tag}",
                f"- **শিক্ষা ও পটভূমি**: {' | '.join(detail)}{aff_tag}",
            ))
        else:
            msg = "Educational qualification and Form 26 occupation details are not available in verified records."
            unavailable_info.append(msg)
            lines.append(_lang_text(
                lang,
                f"- **Education & Background**: {msg}",
                "- **शिक्षा और पृष्ठभूमि**: सत्यापित रिकॉर्ड में शैक्षणिक विवरण उपलब्ध नहीं हैं।",
                "- **শিক্ষা ও পটভূমি**: যাচাইকৃত নথিতে শিক্ষাগত যোগ্যতার তথ্য পাওয়া যায়নি।",
            ))

    # Assets & Liabilities
    if want_all or "assets" in intents:
        if aff and (aff.declared_assets or aff.declared_liabilities):
            a_str = aff.declared_assets or "Not reported"
            l_str = aff.declared_liabilities or "Not reported"
            verified_facts.append(
                f"Sworn Affidavit ({aff.declaration_year}): Assets {a_str}, Liabilities {l_str}{aff_tag}"
            )
            lines.append(_lang_text(
                lang,
                f"- **Declared Assets & Liabilities ({aff.declaration_year} Affidavit)**: Total Assets **{a_str}**, Liabilities **{l_str}**{aff_tag}",
                f"- **घोषित संपत्ति और देनदारी ({aff.declaration_year} हलफनामा)**: कुल संपत्ति **{a_str}**, देनदारी **{l_str}**{aff_tag}",
                f"- **ঘোষিত সম্পত্তি ও দায় ({aff.declaration_year} হলফনামা)**: মোট সম্পত্তি **{a_str}**, দায় **{l_str}**{aff_tag}",
            ))
        else:
            msg = "Form 26 declared assets and liabilities are not available in verified archives for this candidate."
            unavailable_info.append(msg)
            lines.append(_lang_text(
                lang,
                f"- **Assets & Liabilities**: {msg}",
                "- **संपत्ति और देनदारी**: इस उम्मीदवार के लिए सत्यापित फॉर्म 26 संपत्ति विवरण उपलब्ध नहीं हैं।",
                "- **সম্পত্তি ও দায়**: এই প্রার্থীর যাচাইকৃত ফর্ম ২৬ সম্পত্তির তথ্য পাওয়া যায়নি।",
            ))

    # Criminal Cases
    if want_all or "criminal" in intents:
        if aff:
            cases = aff.declared_criminal_cases or []
            pending = sum(1 for c in cases if not c.get("convicted"))
            convicted = sum(1 for c in cases if c.get("convicted"))
            summary = f"{len(cases)} declared case(s) ({pending} pending, {convicted} conviction(s))"
            verified_facts.append(f"Form 26 Criminal Disclosure ({aff.declaration_year}): {summary}{aff_tag}")
            lines.append(_lang_text(
                lang,
                f"- **Criminal Disclosures ({aff.declaration_year})**: **{summary}**. *(Pending cases are allegations only, not convictions.)*{aff_tag}",
                f"- **आपराधिक विवरण ({aff.declaration_year})**: **{summary}**। *(लंबित मामले दोषसिद्धि का प्रमाण नहीं हैं।)*{aff_tag}",
                f"- **ফৌজদারি তথ্য ({aff.declaration_year})**: **{summary}**। *(বিচারাধীন মামলা মানেই দোষী সাব্যস্ত নয়।)*{aff_tag}",
            ))
        else:
            msg = "Form 26 criminal case disclosure is not available for this candidate."
            unavailable_info.append(msg)
            if "criminal" in intents:
                lines.append(_lang_text(
                    lang,
                    f"- **Criminal Disclosures**: {msg}",
                    "- **आपराधिक विवरण**: सत्यापित फॉर्म 26 आपराधिक रिकॉर्ड उपलब्ध नहीं है।",
                    "- **ফৌজদারি তথ্য**: যাচাইকৃত হলফনামার তথ্য পাওয়া যায়নি।",
                ))

    # Election History
    if want_all or "elections" in intents:
        if els:
            wins = sum(1 for e in els if (e.election_result or "").lower() == "won")
            el_cite = next((c["index"] for c in citations if c["source_type"] == "election_result"), None)
            el_tag = f" [{el_cite}]" if el_cite else ""
            recent_items = []
            for e in els[:3]:
                yr = e.election.election_year if e.election else ""
                et = e.election.election_type if e.election else ""
                pct = f" ({e.vote_percentage}% votes)" if e.vote_percentage else ""
                recent_items.append(f"{yr} {et}: {e.election_result}{pct}")
            verified_facts.append(
                f"Election Archive: {len(els)} contest(s), {wins} win(s) — {', '.join(recent_items)}{el_tag}"
            )
            lines.append(_lang_text(
                lang,
                f"- **Election History**: Contested **{len(els)}** election(s) with **{wins}** win(s). Recent: {'; '.join(recent_items)}{el_tag}",
                f"- **चुनावी इतिहास**: कुल **{len(els)}** चुनाव लड़े, **{wins}** जीत। प्रमुख परिणाम: {'; '.join(recent_items)}{el_tag}",
                f"- **নির্বাচনী ইতিহাস**: মোট **{len(els)}**টি নির্বাচনে প্রতিদ্বন্দ্বিতা, **{wins}**টি জয়। সাম্প্রতিক: {'; '.join(recent_items)}{el_tag}",
            ))
        else:
            msg = "Detailed constituency-level historical contest rows are not recorded for this profile."
            unavailable_info.append(msg)

    # Parliamentary Performance
    if want_all or "parliament" in intents:
        parl_cite = next((c["index"] for c in citations if c["source_type"] == "parliament_record"), None)
        p_tag = f" [{parl_cite}]" if parl_cite else ""
        if parl:
            metrics = []
            if parl.attendance_percentage is not None:
                metrics.append(f"Attendance: {parl.attendance_percentage}%")
            if parl.debates_participated is not None:
                metrics.append(f"Debates: {parl.debates_participated}")
            if parl.questions_asked is not None:
                metrics.append(f"Questions: {parl.questions_asked}")
            if parl.private_member_bills is not None:
                metrics.append(f"Bills: {parl.private_member_bills}")
            verified_facts.append(f"Parliamentary Record: {', '.join(metrics)}{p_tag}")
            lines.append(_lang_text(
                lang,
                f"- **Parliamentary Performance**: {', '.join(metrics)}{p_tag}",
                f"- **संसदीय प्रदर्शन**: {', '.join(metrics)}{p_tag}",
                f"- **সংসদীয় কার্যকারিতা**: {', '.join(metrics)}{p_tag}",
            ))
        elif ctx["parl_terms"]:
            terms_str = ", ".join(
                f"{t.house} ({t.constituency_or_state}, {t.start_year or ''}-{t.end_year or 'present'})"
                for t in ctx["parl_terms"][:2]
            )
            verified_facts.append(f"Parliament Membership Terms: {terms_str}")
            msg_att = "MP membership terms are recorded, while Digital Sansad percentage attendance/debate totals are not linked."
            unavailable_info.append(msg_att)
            lines.append(_lang_text(
                lang,
                f"- **Parliamentary Record**: {terms_str}. ({msg_att})",
                f"- **संसदीय रिकॉर्ड**: {terms_str}। (डिजिटल संसद से उपस्थिति प्रतिशत अभी उपलब्ध नहीं है।)",
                f"- **সংসদীয় নথি**: {terms_str}। (উপস্থিতির শতাংশের তথ্য এখনো যুক্ত হয়নি।)",
            ))
        elif "parliament" in intents:
            msg = (
                "Parliamentary attendance and debate metrics are not applicable or not available in verified records "
                f"(current classification: {cand.candidate_type})."
            )
            unavailable_info.append(msg)
            lines.append(_lang_text(
                lang,
                f"- **Parliamentary Performance**: {msg}",
                f"- **संसदीय प्रदर्शन**: इस प्रोफ़ाइल ({cand.candidate_type}) के लिए संसदीय उपस्थिति विवरण उपलब्ध नहीं हैं।",
                f"- **সংসদীয় কার্যকারিতা**: এই প্রোফাইলের ({cand.candidate_type}) জন্য সংসদীয় উপস্থিতির তথ্য পাওয়া যায়নি।",
            ))

    # Promises & Fulfillment Research
    if want_all or "promises" in intents or "fulfillment" in intents:
        if repeated:
            rep_summary = "; ".join(
                f"{r['theme_name']} ({r['verified_mention_count']} mentions across {r['independent_source_count']} independent sources)"
                for r in repeated[:3]
            )
            reported_claims.append(f"Most Repeated Themes: {rep_summary}")
            lines.append(_lang_text(
                lang,
                f"- **Repeated Promise Themes**: {rep_summary}",
                f"- **प्रमुख दोहराए गए वादे**: {rep_summary}",
                f"- **পুনরাবৃত্ত প্রতিশ্রুতির বিষয়**: {rep_summary}",
            ))
        if matched_promises:
            for p in matched_promises[:4]:
                c_refs = "".join(f"[{cid}]" for cid in (p.get("_cite_ids") or [])[:2])
                status_lbl = (p.get("fulfillment_status") or "unable_to_verify").replace("_", " ")
                ev = f" — Evidence: {p['outcome_evidence']}" if p.get("outcome_evidence") else ""
                reported_claims.append(
                    f"[{p['promise_category']} | Status: {status_lbl}] {p['promise_text']}{ev} {c_refs}".strip()
                )
                lines.append(
                    f"  • **[{p['promise_category']}]** {p['promise_text']} *(Fulfillment: {status_lbl}{ev})* {c_refs}"
                )
        else:
            msg = "No candidate-specific promises or manifesto commitments have been extracted yet for this query."
            unavailable_info.append(msg)
            if "promises" in intents or "fulfillment" in intents:
                lines.append(_lang_text(
                    lang,
                    f"- **Political Promises**: {msg}",
                    "- **राजनीतिक वादे**: अभी इस विषय पर सत्यापित वादे या घोषणापत्र विवरण डेटाबेस में नहीं मिले हैं।",
                    "- **রাজনৈতিক প্রতিশ্রুতি**: এই বিষয়ে এখনো কোনো নথিভুক্ত প্রতিশ্রুতি পাওয়া যায়নি।",
                ))

    # Constituency Issues & Live Multi-Step Research
    if "constituency" in intents or live_news:
        if common_themes:
            c_str = "; ".join(
                f"{ct['theme_name']} ({ct['candidate_count']}/{ct['total_candidates']} candidates)"
                for ct in common_themes[:4]
            )
            reported_claims.append(f"Common Promises in {const_disp}: {c_str}")
            lines.append(_lang_text(
                lang,
                f"- **Constituency Focus ({const_disp})**: Shared campaign themes include {c_str}.",
                f"- **क्षेत्रीय मुद्दे ({const_disp})**: इस क्षेत्र में प्रमुख मुद्दे: {c_str}।",
                f"- **নির্বাচনী এলাকার বিষয় ({const_disp})**: প্রধান বিষয়সমূহ: {c_str}।",
            ))
        if live_news:
            lines.append(_lang_text(
                lang,
                "- **Reported Public Coverage (Live Research)**:",
                "- **ताज़ा सार्वजनिक समाचार कवरेज**:",
                "- **সাম্প্রতিক জনসংবাদ সূত্র**:",
            ))
            for item in live_news:
                reported_claims.append(f"Reported News ({item.get('source_name')}): {item['title']} [{item['cite_id']}]")
                lines.append(f"  • {item['title']} *({item.get('source_name')}, {item.get('publication_date') or 'recent'})* [{item['cite_id']}]")

    return lines, {
        "verified_facts": verified_facts,
        "reported_claims": reported_claims,
        "unavailable_info": unavailable_info,
    }


def generate_suggested_questions(candidate: Candidate | None, lang: str = "en") -> list[str]:
    """Generate contextual, candidate-aware research prompts localized to en/hi/bn."""
    if not candidate:
        return {
            "hi": [
                "लोकसभा और विधानसभा में प्रमुख वादे क्या हैं?",
                "दो उम्मीदवारों की संपत्ति और आपराधिक मामलों की तुलना कैसे करें?",
                "मेरे क्षेत्र की प्रमुख विकास परियोजनाएं कौन सी हैं?",
            ],
            "bn": [
                "প্রার্থীদের হলফনামায় সম্পত্তি ও মামলার তথ্য কীভাবে যাচাই করব?",
                "দুই প্রার্থীর নির্বাচনী রেকর্ড তুলনা করুন।",
                "নির্বাচনী এলাকার প্রধান উন্নয়ন প্রতিশ্রুতি কী কী?",
            ],
        }.get(lang, [
            "How do I compare two candidates' declared assets and election records?",
            "What are the most repeated political promises across India?",
            "Show candidates with sworn Form 26 affidavits and parliamentary attendance.",
        ])

    name = candidate.full_name
    const_name = candidate.constituency.constituency_name if candidate.constituency else candidate.state
    is_mp = candidate.candidate_type == "MP" or ParliamentaryRecord.query.filter_by(candidate_id=candidate.id).first() is not None

    if lang == "hi":
        qs = [
            f"{name} की घोषित संपत्ति, देनदारी और आपराधिक मामलों का विवरण क्या है?",
            f"{name} ने कौन से प्रमुख वादे बार-बार किए हैं और उनकी पूर्ति की स्थिति क्या है?",
            f"{const_name} क्षेत्र में विकास और स्थानीय रोजगार के प्रमुख मुद्दे क्या हैं?",
        ]
        if is_mp:
            qs.append(f"संसद में {name} की उपस्थिति, सवालों और बहसों का रिकॉर्ड क्या है?")
        else:
            qs.append(f"{name} का पिछला चुनावी इतिहास और जीत/हार का अंतर कैसा रहा है?")
        return qs

    if lang == "bn":
        qs = [
            f"{name}-এর ঘোষিত সম্পত্তি, দায় ও ফৌজদারি মামলার তথ্য কী?",
            f"{name} কোন কোন প্রতিশ্রুতি বারবার দিয়েছেন এবং সেগুলোর অগ্রগতি কী?",
            f"{const_name} কেন্দ্রে উন্নয়ন ও কর্মসংস্থানের প্রধান ইস্যু কী কী?",
        ]
        if is_mp:
            qs.append(f"সংসদে {name}-এর উপস্থিতি, প্রশ্ন ও বিতর্কের রেকর্ড কেমন?")
        else:
            qs.append(f"{name}-এর বিগত নির্বাচনী ফলাফল ও ভোটের ব্যবধান কত ছিল?")
        return qs

    qs = [
        f"What are {name}'s declared assets, liabilities, education, and criminal case disclosures?",
        f"Which political promises has {name} repeated most often, and is there fulfillment evidence?",
        f"What are the key development and local issues documented in {const_name}?",
    ]
    if is_mp:
        qs.append(f"How has {name} performed in Parliament (attendance, debates, and questions)?")
    else:
        qs.append(f"Summarize {name}'s complete election win/loss history across terms.")
    return qs


def run_netra_ai_research(
    query: str,
    candidate_id: int | None = None,
    compare_candidate_ids: list[int] | None = None,
    language: str | None = None,
    session_token: str | None = None,
    consent_to_store: bool = False,
) -> dict[str, Any]:
    """
    Execute Netra AI RAG + semantic promise search + multi-step public source retrieval
    with strict neutrality and clickable citations.
    """
    clean_query = re.sub(r"[\x00-\x08\x0b-\x1f]", "", (query or "").strip())
    if not clean_query:
        raise ValueError("Please enter a research question.")
    if len(clean_query) > 1200:
        raise ValueError("Question is too long (maximum 1200 characters).")

    lang = _detect_language(clean_query, language)
    allow_live = not bool(current_app.config.get("TESTING"))

    primary_cand = db.session.get(Candidate, candidate_id) if candidate_id else None
    compare_cands: list[Candidate] = []
    for cid in (compare_candidate_ids or [])[:3]:
        if cid and cid != candidate_id:
            c_obj = db.session.get(Candidate, int(cid))
            if c_obj:
                compare_cands.append(c_obj)

    if not compare_cands:
        named = _resolve_named_candidates_in_query(clean_query, exclude_id=candidate_id)
        if not primary_cand and named:
            primary_cand = named[0]
            compare_cands = named[1:]
        elif primary_cand and named:
            compare_cands = named

    intents = _classify_intents(clean_query, has_compare_ids=bool(compare_cands))
    is_persuasion = bool(PERSUASION_PATTERNS.search(clean_query))

    combined_citations: list[dict[str, Any]] = []
    answer_sections: list[str] = []
    verified_all: list[str] = []
    claims_all: list[str] = []
    unavailable_all: list[str] = []
    steps_trace: list[str] = []

    if is_persuasion:
        neutral_notice = _lang_text(
            lang,
            "**Political Neutrality Notice**: Netra AI is a non-partisan research tool and does not endorse candidates or advise whom to vote for. Below is a purely factual summary from available records so you can evaluate independently.",
            "**निष्पक्षता सूचना**: Netra AI एक गैर-पक्षपाती शोध सहायक है और किसी भी उम्मीदवार को वोट देने की सलाह नहीं देता। स्वतंत्र मूल्यांकन के लिए नीचे केवल तथ्यात्मक विवरण प्रस्तुत है।",
            "**নিরপেক্ষতা বিজ্ঞপ্তি**: Netra AI একটি নিরপেক্ষ তথ্য-সহায়ক; এটি কাউকে ভোট দেওয়ার পরামর্শ দেয় না। নিচে শুধুমাত্র যাচাইকৃত তথ্য তুলে ধরা হলো।",
        )
        answer_sections.append(neutral_notice)

    def merge_citations(ctx_cites: list[dict[str, Any]]) -> dict[int, int]:
        remap: dict[int, int] = {}
        for cc in ctx_cites:
            existing = next(
                (x for x in combined_citations if x["url"] == cc["url"] and x["title"] == cc["title"]),
                None,
            )
            if existing:
                remap[cc["index"]] = existing["index"]
            else:
                new_idx = len(combined_citations) + 1
                remap[cc["index"]] = new_idx
                combined_citations.append({**cc, "index": new_idx})
        return remap

    target_candidates = [c for c in ([primary_cand] + compare_cands) if c is not None]
    if not target_candidates:
        answer_sections.append(_lang_text(
            lang,
            "No candidate is currently selected. Search and attach a politician above or scan a poster via Netra Scan to run source-cited RAG research.",
            "अभी कोई उम्मीदवार चयनित नहीं है। स्रोत-आधारित शोध के लिए ऊपर किसी नेता को चुनें या Netra Scan से पोस्टर स्कैन करें।",
            "এখনো কোনো প্রার্থী নির্বাচন করা হয়নি। প্রমাণ-ভিত্তিক গবেষণার জন্য উপরে কোনো নেতা নির্বাচন করুন বা Netra Scan দিয়ে পোস্টার স্ক্যান করুন।",
        ))
        unavailable_all.append("No primary politician context selected yet.")
        steps_trace.append("Awaiting candidate or comparison context selection.")
    else:
        for cand in target_candidates:
            ctx = _collect_candidate_rag_context(cand, clean_query, intents, allow_live=allow_live)
            remap = merge_citations(ctx["citations"])

            def _remap_text(txt: str) -> str:
                return re.sub(r"\[(\d+)\]", lambda m: f"[{remap.get(int(m.group(1)), int(m.group(1)))}]", txt)

            sec_lines, bd = _format_candidate_summary_block(ctx, intents, lang)
            answer_sections.append("\n".join(_remap_text(l) for l in sec_lines))
            verified_all.extend(_remap_text(x) for x in bd["verified_facts"])
            claims_all.extend(_remap_text(x) for x in bd["reported_claims"])
            unavailable_all.extend(bd["unavailable_info"])
            steps_trace.append(
                f"Retrieved {len(ctx['affidavits'])} affidavit(s), {len(ctx['elections'])} election record(s), "
                f"semantically matched {len(ctx['matched_promises'])} promise(s) for {cand.full_name}"
                + (f", plus {len(ctx['live_news'])} live news sources." if ctx["live_news"] else ".")
            )

        facts_blob = "\n".join(answer_sections)
        gemini_answer = _call_gemini_grounded_synthesis(clean_query, lang, facts_blob, combined_citations)
        final_answer = gemini_answer or "\n\n".join(answer_sections)
    if not target_candidates:
        final_answer = "\n\n".join(answer_sections)

    research_breakdown = {
        "verified_facts": verified_all[:12],
        "reported_claims": claims_all[:12],
        "ai_summary": " ".join(steps_trace),
        "unavailable_info": list(dict.fromkeys(unavailable_all))[:8],
    }

    tok = session_token or uuid.uuid4().hex
    if consent_to_store:
        sess = ChatSession.query.filter_by(session_token=tok).first()
        if not sess:
            sess = ChatSession(
                session_token=tok,
                primary_candidate_id=primary_cand.id if primary_cand else None,
                compare_candidate_ids=[c.id for c in compare_cands],
                constituency_id=primary_cand.constituency_id if primary_cand else None,
                language=lang,
                consent_to_store=True,
            )
            db.session.add(sess)
            db.session.flush()
        else:
            sess.primary_candidate_id = primary_cand.id if primary_cand else sess.primary_candidate_id
            sess.compare_candidate_ids = [c.id for c in compare_cands]
            sess.language = lang
            sess.consent_to_store = True

        db.session.add(
            ChatMessage(
                session_id=sess.id,
                role="user",
                content=clean_query,
                language=lang,
                intent=",".join(intents),
            )
        )
        db.session.add(
            ChatMessage(
                session_id=sess.id,
                role="assistant",
                content=final_answer,
                language=lang,
                intent=",".join(intents),
                citations=combined_citations,
                research_breakdown=research_breakdown,
            )
        )
        db.session.commit()

    return {
        "session_token": tok,
        "consent_stored": bool(consent_to_store),
        "language": lang,
        "intents": intents,
        "answer": final_answer,
        "citations": combined_citations,
        "research_breakdown": research_breakdown,
        "primary_candidate": primary_cand.to_summary_dict() if primary_cand else None,
        "compared_candidates": [c.to_summary_dict() for c in compare_cands],
        "suggested_questions": generate_suggested_questions(primary_cand, lang),
    }


def inspect_source_details(url: str, candidate_id: int | None = None) -> dict[str, Any]:
    """Return full provenance metadata for Netra AI's source inspection drawer."""
    clean_url = (url or "").strip()
    doc = SourceDocument.query.filter_by(document_url=clean_url).first() if clean_url else None
    p_sources = PromiseSource.query.filter_by(source_url=clean_url).limit(5).all() if clean_url else []
    c_sources_q = Source.query.filter_by(source_url=clean_url)
    if candidate_id:
        c_sources_q = c_sources_q.filter_by(candidate_id=candidate_id)
    c_sources = c_sources_q.limit(5).all()

    return {
        "url": clean_url,
        "source_document": doc.to_dict() if doc else None,
        "promise_evidences": [ps.to_dict() for ps in p_sources],
        "candidate_sources": [cs.to_dict() for cs in c_sources],
    }
