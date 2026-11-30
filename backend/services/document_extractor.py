import csv
import hashlib
import io
import json
import re
from typing import Any
from bs4 import BeautifulSoup
from pypdf import PdfReader


def compute_sha256(content: bytes | str) -> str:
    if isinstance(content, str):
        content = content.encode("utf-8")
    return hashlib.sha256(content).hexdigest()


def normalize_name(name: str) -> str:
    return re.sub(r"\s+", " ", (name or "").strip()).title()


def normalize_party(party_str: str) -> tuple[str, str]:
    """Return (canonical_party_name, abbreviation)."""
    raw = (party_str or "").strip()
    upper = raw.upper()
    mapping = {
        "BJP": ("Bharatiya Janata Party", "BJP"),
        "BHARATIYA JANATA PARTY": ("Bharatiya Janata Party", "BJP"),
        "INC": ("Indian National Congress", "INC"),
        "INDIAN NATIONAL CONGRESS": ("Indian National Congress", "INC"),
        "AAP": ("Aam Aadmi Party", "AAP"),
        "AAM AADMI PARTY": ("Aam Aadmi Party", "AAP"),
        "AITC": ("All India Trinamool Congress", "AITC"),
        "TMC": ("All India Trinamool Congress", "AITC"),
        "ALL INDIA TRINAMOOL CONGRESS": ("All India Trinamool Congress", "AITC"),
        "SP": ("Samajwadi Party", "SP"),
        "SAMAJWADI PARTY": ("Samajwadi Party", "SP"),
        "DMK": ("Dravida Munnetra Kazhagam", "DMK"),
        "CPI(M)": ("Communist Party of India (Marxist)", "CPI(M)"),
        "CPIM": ("Communist Party of India (Marxist)", "CPI(M)"),
        "IND": ("Independent", "IND"),
        "INDEPENDENT": ("Independent", "IND"),
    }
    if upper in mapping:
        return mapping[upper]
    abbr = "".join(w[0] for w in raw.split() if w)[:8].upper() or "IND"
    return (raw or "Independent", abbr)


def parse_csv_candidates(csv_text: str) -> list[dict[str, Any]]:
    reader = csv.DictReader(io.StringIO(csv_text))
    records: list[dict[str, Any]] = []
    for row in reader:
        cleaned = {k.strip().lower(): (v.strip() if isinstance(v, str) else v) for k, v in row.items() if k}
        if cleaned.get("full_name") or cleaned.get("name") or cleaned.get("candidate_name"):
            records.append(cleaned)
    return records


def parse_json_candidates(json_text: str) -> list[dict[str, Any]]:
    data = json.loads(json_text)
    if isinstance(data, dict) and "candidates" in data:
        data = data["candidates"]
    if not isinstance(data, list):
        raise ValueError("JSON dataset must be a list of candidate objects or contain a 'candidates' array.")
    return [item for item in data if isinstance(item, dict)]


def extract_text_from_pdf(pdf_bytes: bytes) -> str:
    reader = PdfReader(io.BytesIO(pdf_bytes))
    pages = [page.extract_text() or "" for page in reader.pages]
    return "\n".join(pages).strip()


def extract_text_from_html(html_text: str) -> str:
    soup = BeautifulSoup(html_text, "html.parser")
    for tag in soup(["script", "style", "noscript"]):
        tag.decompose()
    return re.sub(r"\s+", " ", soup.get_text(" ")).strip()
