import io
import os
from pathlib import Path
from typing import Any
import cv2
import numpy as np
import requests
from PIL import Image, ImageOps

BASE_DIR = Path(__file__).resolve().parent.parent
MODELS_DIR = BASE_DIR / "models_cache"
PORTRAIT_CACHE_DIR = BASE_DIR / "portrait_cache"
YUNET_PATH = MODELS_DIR / "face_detection_yunet_2023mar.onnx"
SFACE_PATH = MODELS_DIR / "face_recognition_sface_2021dec.onnx"

HEADERS = {"User-Agent": "NETRA-Vision/1.0 (civic-transparency)"}

_DETECTOR = None
_RECOGNIZER = None
# Cache candidate embeddings: candidate_id -> (photo_url, numpy.ndarray feature)
_EMBEDDING_CACHE: dict[int, tuple[str, np.ndarray]] = {}


def _get_models():
    global _DETECTOR, _RECOGNIZER
    if not YUNET_PATH.exists() or not SFACE_PATH.exists():
        return None, None
    if _DETECTOR is None:
        _DETECTOR = cv2.FaceDetectorYN.create(
            str(YUNET_PATH), "", (320, 320), score_threshold=0.6, nms_threshold=0.3, top_k=20
        )
    if _RECOGNIZER is None:
        _RECOGNIZER = cv2.FaceRecognizerSF.create(str(SFACE_PATH), "")
    return _DETECTOR, _RECOGNIZER


def _bytes_to_bgr(raw_bytes: bytes) -> np.ndarray | None:
    try:
        pil_img = ImageOps.exif_transpose(Image.open(io.BytesIO(raw_bytes))).convert("RGB")
        # Resize very large images for fast detection while preserving facial detail
        if max(pil_img.size) > 1200:
            pil_img.thumbnail((1200, 1200), Image.Resampling.LANCZOS)
        rgb = np.array(pil_img)
        return cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
    except Exception:
        return None


def extract_face_features(bgr_img: np.ndarray) -> list[np.ndarray]:
    """Detect all faces in a BGR image and return 128-D SFace feature vectors."""
    detector, recognizer = _get_models()
    if detector is None or recognizer is None or bgr_img is None:
        return []

    h, w = bgr_img.shape[:2]
    if h < 20 or w < 20:
        return []

    detector.setInputSize((w, h))
    _, faces = detector.detect(bgr_img)
    if faces is None or len(faces) == 0:
        return []

    features: list[np.ndarray] = []
    # Sort faces by bounding box area descending (largest/primary faces first)
    sorted_faces = sorted(faces, key=lambda f: f[2] * f[3], reverse=True)
    for face in sorted_faces[:5]:
        aligned = recognizer.alignCrop(bgr_img, face)
        feat = recognizer.feature(aligned)
        features.append(feat)
    return features


def _get_candidate_embedding(cand: Any) -> np.ndarray | None:
    if not cand.photograph_url:
        return None
    cached = _EMBEDDING_CACHE.get(cand.id)
    if cached and cached[0] == cand.photograph_url:
        return cached[1]

    PORTRAIT_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    cache_file = PORTRAIT_CACHE_DIR / f"cand_{cand.id}.jpg"
    raw_bytes: bytes | None = None

    if cache_file.exists() and cache_file.stat().st_size > 500:
        raw_bytes = cache_file.read_bytes()
    else:
        try:
            resp = requests.get(cand.photograph_url, headers=HEADERS, timeout=6)
            if resp.status_code == 200 and len(resp.content) > 500:
                raw_bytes = resp.content
                cache_file.write_bytes(raw_bytes)
        except requests.RequestException:
            return None

    if not raw_bytes:
        return None

    bgr = _bytes_to_bgr(raw_bytes)
    if bgr is None:
        return None
    feats = extract_face_features(bgr)
    if not feats:
        return None

    _EMBEDDING_CACHE[cand.id] = (cand.photograph_url, feats[0])
    return feats[0]


def match_faces_in_poster(image_bytes: bytes, candidates: list[Any]) -> dict[str, Any]:
    """
    Detect faces in an uploaded poster image and match against indexed candidate portraits
    using OpenCV YuNet + SFace cosine similarity.
    """
    _, recognizer = _get_models()
    if recognizer is None:
        return {"enabled": False, "faces_detected": 0, "matches": []}

    bgr = _bytes_to_bgr(image_bytes)
    if bgr is None:
        return {"enabled": True, "faces_detected": 0, "matches": []}

    poster_feats = extract_face_features(bgr)
    if not poster_feats:
        return {"enabled": True, "faces_detected": 0, "matches": []}

    matches: list[dict[str, Any]] = []
    for cand in candidates:
        cand_feat = _get_candidate_embedding(cand)
        if cand_feat is None:
            continue

        best_sim = -1.0
        for p_feat in poster_feats:
            sim = float(
                recognizer.match(
                    p_feat, cand_feat, cv2.FaceRecognizerSF_FR_COSINE
                )
            )
            best_sim = max(best_sim, sim)

        # OpenCV SFace official cosine threshold is 0.363; accept >= 0.33 for ranked user confirmation
        if best_sim >= 0.33:
            confidence = min(99, max(40, round((best_sim - 0.18) * 145)))
            matches.append(
                {
                    "candidate": cand.to_summary_dict(),
                    "confidence": confidence,
                    "face_similarity": round(best_sim, 3),
                    "confidence_label": (
                        "High" if confidence >= 72 else "Medium" if confidence >= 48 else "Low"
                    ),
                    "matched_signals": ["face_recognition"],
                }
            )

    matches.sort(key=lambda x: x["confidence"], reverse=True)
    return {
        "enabled": True,
        "faces_detected": len(poster_feats),
        "matches": matches[:5],
    }
