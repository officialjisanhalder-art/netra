import io
import re
import shutil
from pathlib import Path
from typing import Any
import numpy as np
from PIL import Image, ImageEnhance, ImageOps

try:
    import pytesseract
except ImportError:
    pytesseract = None

try:
    from rapidocr_onnxruntime import RapidOCR
except ImportError:
    RapidOCR = None

_RAPID_OCR_INSTANCE = None


def _get_rapid_ocr():
    global _RAPID_OCR_INSTANCE
    if _RAPID_OCR_INSTANCE is None and RapidOCR is not None:
        _RAPID_OCR_INSTANCE = RapidOCR()
    return _RAPID_OCR_INSTANCE


LANG_MAP = {
    "auto": "eng+hin+ben",
    "en": "eng",
    "hi": "hin+eng",
    "bn": "ben+eng",
}

KNOWN_PARTIES = [
    ("Bharatiya Janata Party", ["bjp", "bhartiya janata party", "bharatiya janata party", "कमल", "भाजपा", "পদ্ম", "বিজেপি"], "Lotus"),
    ("Indian National Congress", ["inc", "congress", "indian national congress", "हाथ", "कांग्रेस", "হাত", "কংগ্রেস"], "Hand"),
    ("Aam Aadmi Party", ["aap", "aam aadmi party", "झाड़ू", "आम आदमी पार्टी", "ঝাড়ু", "আপ"], "Broom"),
    ("All India Trinamool Congress", ["aitc", "tmc", "trinamool", "তৃণমূল", "জোড়া ফুল", "तृणमूल"], "Flowers & Grass"),
    ("Samajwadi Party", ["sp", "samajwadi", "साइकिल", "समाजवादी"], "Bicycle"),
    ("Dravida Munnetra Kazhagam", ["dmk", "dravida munnetra kazhagam"], "Rising Sun"),
    ("Communist Party of India (Marxist)", ["cpim", "cpi(m)", "cpm", "মার্ক্সবাদী", "হাতুড়ি কাস্তে"], "Hammer, Sickle and Star"),
    ("Shiv Sena (Uddhav Balasaheb Thackeray)", ["ssubt", "shiv sena (ubt)", "flaming torch", "मशाल"], "Flaming Torch"),
    ("Nationalist Congress Party", ["ncp", "nationalist congress party"], "Clock"),
    ("Janata Dal (United)", ["jdu", "jd(u)", "janata dal (united)"], "Arrow"),
    ("Independent", ["independent", "ind", "निर्दलीय", "স্বতন্ত্র"], "Various"),
]


def preprocess_image(image_bytes: bytes, rotate_deg: int = 0, enhance: bool = False) -> Image.Image:
    """Load, orient, and resize poster image for OCR readability."""
    img = Image.open(io.BytesIO(image_bytes))
    img = ImageOps.exif_transpose(img).convert("RGB")

    if rotate_deg % 360 != 0:
        img = img.rotate(-rotate_deg, expand=True)

    # Cap max dimension at 1800px while preserving aspect ratio
    max_dim = 1800
    if max(img.size) > max_dim:
        img.thumbnail((max_dim, max_dim), Image.Resampling.LANCZOS)

    if enhance:
        gray = ImageOps.grayscale(img)
        gray = ImageOps.autocontrast(gray, cutoff=1)
        enhancer = ImageEnhance.Sharpness(gray)
        img = enhancer.enhance(1.5)

    return img


def run_ocr(image: Image.Image, language: str = "auto") -> dict[str, Any]:
    """Run OCR on preprocessed image using RapidOCR (built-in) or Tesseract if installed."""
    # 1. Try RapidOCR (works out of the box on Windows/Linux without external binaries)
    rapid = _get_rapid_ocr()
    if rapid is not None:
        try:
            rgb_array = np.array(image.convert("RGB"))
            result, _ = rapid(rgb_array)
            if result:
                lines = [item[1].strip() for item in result if len(item) >= 2 and item[1].strip()]
                text = "\n".join(lines).strip()
                if text:
                    return {"text": text, "engine": "rapidocr-onnxruntime", "warning": None}
        except Exception:
            pass

    # 2. Try Tesseract if available in PATH
    tesseract_cmd = shutil.which("tesseract")
    if pytesseract is not None and tesseract_cmd:
        lang_code = LANG_MAP.get(language, "eng+hin+ben")
        try:
            text = pytesseract.image_to_string(image, lang=lang_code)
            return {"text": text.strip(), "engine": f"tesseract:{lang_code}", "warning": None}
        except Exception:
            try:
                text = pytesseract.image_to_string(image, lang="eng")
                return {
                    "text": text.strip(),
                    "engine": "tesseract:eng",
                    "warning": "Requested language pack not found; fell back to English OCR.",
                }
            except Exception as exc:
                return {"text": "", "engine": "error", "warning": f"OCR failed: {exc}"}

    if rapid is not None:
        return {
            "text": "",
            "engine": "rapidocr-onnxruntime",
            "warning": "No readable text detected in this image. Try rotating, cropping closer, or typing key text below.",
        }

    return {
        "text": "",
        "engine": "unavailable",
        "warning": (
            "No local OCR engine available. "
            "You can enter or edit poster text manually below to test entity extraction and matching."
        ),
    }


def extract_entities(
    text: str,
    known_constituencies: list[str] | None = None,
    known_candidate_names: list[str] | None = None,
) -> dict[str, Any]:
    """Extract structured candidate, party, constituency, year, and slogan entities from poster text."""
    cleaned = re.sub(r"\s+", " ", text or "").strip()
    lower = cleaned.lower()

    # 1. Election year (4-digit year between 1990 and 2030)
    years = sorted(
        {int(y) for y in re.findall(r"\b(199\d|20[0-2]\d|2030)\b", cleaned)},
        reverse=True,
    )

    # 2. Party & symbol detection
    detected_parties: list[dict[str, str]] = []
    for canonical, keywords, symbol in KNOWN_PARTIES:
        for kw in keywords:
            if re.search(rf"(?<!\w){re.escape(kw.lower())}(?!\w)", lower) or (
                not kw.isascii() and kw in cleaned
            ):
                detected_parties.append({"party_name": canonical, "symbol": symbol, "matched_term": kw})
                break

    # 3. Constituency detection
    detected_constituencies: list[str] = []
    for c_name in known_constituencies or []:
        if c_name.lower() in lower:
            detected_constituencies.append(c_name)

    # 4. Candidate name detection (match known names/aliases or extract capitalized phrases)
    detected_names: list[str] = []
    for cand_name in known_candidate_names or []:
        if cand_name and cand_name.lower() in lower:
            detected_names.append(cand_name)

    # Heuristic fallback for English Title-Case or ALL-CAPS names (2-3 words)
    if not detected_names and text:
        noise_prefix = re.compile(
            r"\b(vote|for|support|elect|shri|smt|dr|chief|minister|honble|mp|mla|candidate|party|all|india)\b",
            flags=re.IGNORECASE,
        )
        skip_words = {
            "lok sabha", "vidhan sabha", "indian national", "bharatiya janata",
            "aam aadmi", "trinamool congress", "election commission", "new delhi",
            "west bengal", "uttar pradesh", "tamil nadu",
        }
        for raw_line in (text or "").splitlines():
            clean_line = re.sub(r"\s+", " ", noise_prefix.sub(" ", raw_line)).strip()
            cap_phrases = re.findall(
                r"\b([A-Z][a-z]{2,}(?:\s+[A-Z][a-z]{2,}){1,2}|[A-Z]{2,}(?:\s+[A-Z]{2,}){1,2})\b",
                clean_line,
            )
            for phrase in cap_phrases:
                if phrase.lower() not in skip_words and phrase not in detected_names:
                    detected_names.append(phrase)

    # 5. Slogan / election reference lines
    lines = [ln.strip() for ln in (text or "").splitlines() if ln.strip()]
    election_refs = [
        ln for ln in lines
        if any(k in ln.lower() for k in ["vote", "election", "lok sabha", "vidhan sabha", "mp", "mla", "मतदान", "ভোট"])
    ]

    return {
        "raw_text": text or "",
        "candidate_names": detected_names[:5],
        "parties": detected_parties,
        "constituencies": detected_constituencies[:3],
        "election_years": years,
        "election_references": election_refs[:4],
    }
