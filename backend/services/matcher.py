from difflib import SequenceMatcher
from typing import Any


def _similarity(a: str, b: str) -> float:
    if not a or not b:
        return 0.0
    return SequenceMatcher(None, a.lower().strip(), b.lower().strip()).ratio()


def match_candidates(extracted: dict[str, Any], candidates: list[Any]) -> list[dict[str, Any]]:
    """
    Multi-signal candidate matching using name/aliases, party/symbol, constituency, and election year.
    Returns ranked candidates with confidence indicators (0-100) and matched signals.
    Never auto-confirms; the user must confirm the match.
    """
    raw_text = (extracted.get("raw_text") or "").lower()
    names = extracted.get("candidate_names") or []
    parties = [p["party_name"].lower() for p in (extracted.get("parties") or [])]
    constituencies = [c.lower() for c in (extracted.get("constituencies") or [])]
    years = set(extracted.get("election_years") or [])

    scored: list[dict[str, Any]] = []

    for cand in candidates:
        score = 0.0
        signals: list[str] = []

        # Signal 1: Candidate name & multilingual aliases (up to 55 points)
        all_names = [cand.full_name] + [
            a.strip() for a in (cand.aliases or "").split(",") if a.strip()
        ]
        raw_spaceless = raw_text.replace(" ", "")
        raw_tokens = set(raw_text.replace(",", " ").replace(".", " ").split())
        best_name_sim = 0.0
        for alias in all_names:
            a_lower = alias.lower()
            if raw_text and (a_lower in raw_text or a_lower.replace(" ", "") in raw_spaceless):
                best_name_sim = 1.0
                break
            a_tokens = [t for t in a_lower.split() if len(t) > 1]
            if a_tokens and raw_tokens:
                matched_toks = sum(1 for t in a_tokens if t in raw_tokens or t in raw_spaceless)
                if matched_toks > 0:
                    best_name_sim = max(best_name_sim, matched_toks / len(a_tokens))
            for q_name in names:
                best_name_sim = max(best_name_sim, _similarity(q_name, alias))
                q_tokens = set(q_name.lower().split())
                if q_tokens and a_tokens:
                    overlap = len(q_tokens & set(a_tokens)) / max(len(q_tokens), len(a_tokens))
                    best_name_sim = max(best_name_sim, overlap)

        if best_name_sim >= 0.45:
            score += best_name_sim * 55.0
            signals.append("name")

        # Signal 2: Political party / abbreviation / symbol (up to 20 points)
        if cand.party:
            p_name = cand.party.party_name.lower()
            p_abbr = cand.party.party_abbreviation.lower()
            p_sym = (cand.party.party_symbol or "").lower()
            if (
                p_name in parties
                or (raw_text and (p_name in raw_text or p_abbr in raw_text.split()))
                or (p_sym and p_sym in raw_text)
            ):
                score += 20.0
                signals.append("party")

        # Signal 3: Constituency / State (up to 15 points)
        if cand.constituency:
            c_name = cand.constituency.constituency_name.lower()
            if c_name in constituencies or (raw_text and c_name in raw_text):
                score += 15.0
                signals.append("constituency")
            elif raw_text and cand.state.lower() in raw_text:
                score += 7.0
                signals.append("state")

        # Signal 4: Election year (up to 10 points)
        cand_years = {
            er.election.election_year
            for er in cand.election_records
            if er.election and er.election.election_year
        }
        if years and (years & cand_years):
            score += 10.0
            signals.append("election_year")

        confidence = min(99, round(score))
        # Prevent false-positive matches solely on party/year when a different candidate or no constituency matched
        has_identity_signal = ("name" in signals) or ("constituency" in signals)
        if confidence >= 25 and (has_identity_signal or (not names and confidence >= 30)):
            scored.append(
                {
                    "candidate": cand.to_summary_dict(),
                    "confidence": confidence,
                    "confidence_label": (
                        "High" if confidence >= 70 else "Medium" if confidence >= 45 else "Low"
                    ),
                    "matched_signals": signals,
                }
            )

    scored.sort(key=lambda x: x["confidence"], reverse=True)
    return scored[:8]
