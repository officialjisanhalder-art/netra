from difflib import SequenceMatcher
from typing import Any
from models import (
    db,
    Candidate,
    CandidateElectionRecord,
    CandidateAffidavit,
    ParliamentaryRecord,
    LegislativeRecord,
    Source,
    SourceDocument,
    DataChangeHistory,
)


def detect_duplicate_candidates(threshold: float = 0.86, max_pairs: int = 50) -> list[dict[str, Any]]:
    """Detect pairs of candidate records that likely represent the same person (bucketed for scale)."""
    rows = Candidate.query.with_entities(
        Candidate.id, Candidate.full_name, Candidate.state
    ).order_by(Candidate.id.asc()).all()
    if not rows:
        return []

    buckets: dict[tuple[str, str], list[tuple[int, str, str]]] = {}
    for cid, full_name, state in rows:
        st = (state or "").strip().lower()
        name_clean = (full_name or "").strip().lower()
        if not name_clean:
            continue
        key = (st, name_clean[:3])
        buckets.setdefault(key, []).append((cid, full_name, st))

    pair_ids: list[tuple[int, int, float]] = []
    for bucket in buckets.values():
        n = len(bucket)
        if n < 2:
            continue
        # Cap within very large identical-prefix buckets to prevent quadratic blowup
        sample = bucket[:120]
        for i in range(len(sample)):
            id_a, name_a, _ = sample[i]
            low_a = name_a.lower()
            for j in range(i + 1, len(sample)):
                id_b, name_b, _ = sample[j]
                sim = SequenceMatcher(None, low_a, name_b.lower()).ratio()
                if sim >= threshold:
                    pair_ids.append((id_a, id_b, sim))
                    if len(pair_ids) >= max_pairs:
                        break
            if len(pair_ids) >= max_pairs:
                break
        if len(pair_ids) >= max_pairs:
            break

    duplicates: list[dict[str, Any]] = []
    for id_a, id_b, sim in pair_ids:
        a = db.session.get(Candidate, id_a)
        b = db.session.get(Candidate, id_b)
        if not a or not b:
            continue
        duplicates.append(
            {
                "candidate_a": a.to_summary_dict(),
                "candidate_b": b.to_summary_dict(),
                "similarity": round(sim * 100),
                "reason": "High name similarity in same state",
            }
        )
    return duplicates


def merge_candidates(primary_id: int, duplicate_id: int, actor: str = "admin") -> Candidate:
    """
    Merge duplicate_id into primary_id, preserving all historical election records,
    affidavits, parliamentary/legislative records, and source provenance.
    """
    if primary_id == duplicate_id:
        raise ValueError("Cannot merge a candidate with itself")

    primary = db.session.get(Candidate, primary_id)
    dup = db.session.get(Candidate, duplicate_id)
    if not primary or not dup:
        raise ValueError("One or both candidate IDs not found")

    # Merge aliases
    existing_aliases = {a.strip() for a in (primary.aliases or "").split(",") if a.strip()}
    if dup.full_name != primary.full_name:
        existing_aliases.add(dup.full_name)
    for a in (dup.aliases or "").split(","):
        if a.strip():
            existing_aliases.add(a.strip())
    primary.aliases = ", ".join(sorted(existing_aliases))

    # Re-assign child records to primary candidate
    for model in (
        CandidateElectionRecord,
        CandidateAffidavit,
        ParliamentaryRecord,
        LegislativeRecord,
        Source,
        SourceDocument,
    ):
        model.query.filter_by(candidate_id=dup.id).update({"candidate_id": primary.id})

    db.session.add(
        DataChangeHistory(
            candidate_id=primary.id,
            table_name="candidates",
            record_id=primary.id,
            change_type="merge",
            field_name="merged_from_id",
            old_value=str(dup.id),
            new_value=f"Merged {dup.full_name} (#{dup.id}) into {primary.full_name} (#{primary.id})",
            changed_by=actor,
        )
    )

    db.session.delete(dup)
    db.session.commit()
    return primary
