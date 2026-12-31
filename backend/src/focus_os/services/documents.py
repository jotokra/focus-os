"""Documents Photo Drop-Zone: OpenCV scan enhancement, OCR PDF builder, triage, and filing."""

from __future__ import annotations

import contextlib
import hashlib
import importlib
import io
import json
import os
import re
import shutil
import sqlite3
import subprocess
import tempfile
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import cv2
import httpx
import numpy as np
from PIL import Image, ImageOps
from pypdf import PdfWriter

from focus_os.config import Settings
from focus_os.db import Database
from focus_os.models import (
    ApprovalCreate,
    DocumentOut,
    DocumentSyncResultOut,
    TaskCreate,
)
from focus_os.services.approvals import create_approval
from focus_os.services.tasks import create_task, today_utc_date, utc_now_iso
from focus_os.services.vault import VaultService

DOCUMENT_CATEGORIES: tuple[str, ...] = (
    "Insurance",
    "Tax",
    "Finance",
    "Health",
    "Housing",
    "Utilities",
    "Work",
    "General",
)
IMAGE_EXTENSIONS: frozenset[str] = frozenset(
    {".jpg", ".jpeg", ".png", ".webp", ".heic", ".tif", ".tiff"}
)
PREVIEW_SUBDIR = ".previews"
PREVIEW_MAX_WIDTH = 640
OCR_EXCERPT_MAX_CHARS = 500
MAX_IMAGE_BYTES = 50 * 1024 * 1024

_CATEGORY_KEYWORDS: dict[str, tuple[str, ...]] = {
    "Insurance": (
        "insurance",
        "versicherung",
        "allianz",
        "axa",
        "ergo",
        "hdi",
        "huk",
        "policy",
        "police",
        "versicherungsschein",
        "haftpflicht",
        "hausrat",
        "kfz",
        "claim",
        "schaden",
        "beitrag",
        "premium",
    ),
    "Tax": (
        "tax",
        "taxes",
        "finanzamt",
        "steuer",
        "steuerbescheid",
        "steuernummer",
        "einkommensteuer",
        "elster",
        "vat",
        "mwst",
        "irs",
        "1099",
        "w-2",
        "tax return",
    ),
    "Finance": (
        "invoice",
        "rechnung",
        "mahnung",
        "zahlungserinnerung",
        "inkasso",
        "bank",
        "sparkasse",
        "dkb",
        "comdirect",
        "iban",
        "bic",
        "sepa",
        "kontoauszug",
        "statement",
        "amount due",
        "payment due",
        "balance due",
        "kredit",
        "credit",
        "zahlung",
    ),
    "Health": (
        "doctor",
        "arzt",
        "praxis",
        "clinic",
        "klinik",
        "hospital",
        "krankenhaus",
        "krankenkasse",
        "prescription",
        "rezept",
        "medical",
        "patient",
        "dentist",
        "zahnarzt",
        "befund",
        "labor",
        "gesundheit",
        "health",
        "barmer",
    ),
    "Housing": (
        "rent",
        "miete",
        "landlord",
        "vermieter",
        "hausverwaltung",
        "lease",
        "mietvertrag",
        "nebenkosten",
        "betriebskosten",
        "wohnung",
        "apartment",
        "mortgage",
        "hypothek",
        "kaution",
        "immobilie",
    ),
    "Utilities": (
        "electricity",
        "strom",
        "gas",
        "water",
        "wasser",
        "internet",
        "telekom",
        "vodafone",
        "stadtwerke",
        "energie",
        "energy",
        "broadband",
        "glasfaser",
        "fiber",
        "meter",
        "zaehler",
        "zähler",
        "utility",
    ),
    "Work": (
        "employment",
        "arbeitsvertrag",
        "salary",
        "gehalt",
        "gehaltsabrechnung",
        "lohn",
        "payroll",
        "employer",
        "arbeitgeber",
        "payslip",
        "personalabteilung",
        "offer letter",
        "contract",
    ),
}

_ORG_HINTS: tuple[str, ...] = (
    "gmbh",
    "ag",
    "inc",
    "llc",
    "ltd",
    "insurance",
    "versicherung",
    "bank",
    "finanzamt",
    "stadtwerke",
    "clinic",
    "klinik",
    "hausverwaltung",
    "telekom",
    "vodafone",
    "allianz",
    "authority",
    "department",
    "office",
    "services",
    "group",
    "corp",
)

_ACTION_KEYWORDS: tuple[str, ...] = (
    "pay",
    "reply",
    "submit",
    "sign",
    "call",
    "deadline",
    "overdue",
    "mahnung",
    "frist",
    "zahlen",
    "überweisen",
    "ueberweisen",
    "zurücksenden",
    "unterschreiben",
    "einreichen",
    "action required",
    "response required",
    "please respond",
    "bitte senden",
    "fällig",
    "faellig",
)

_ISO_DATE_RE = re.compile(r"\b(20\d{2})-(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])\b")
_DE_DATE_RE = re.compile(r"\b(0?[1-9]|[12]\d|3[01])\.(0?[1-9]|1[0-2])\.(20\d{2})\b")
_US_DATE_RE = re.compile(r"\b(0?[1-9]|1[0-2])/(0?[1-9]|[12]\d|3[01])/(20\d{2})\b")
_DEADLINE_CUE_RE = re.compile(
    r"(?:please\s+pay\s+by|pay\s+(?:by|before|until)|due\s+(?:by|date|on)?|"
    r"deadline(?:\s*:)?|respond\s+by|reply\s+by|submit\s+by|"
    r"bis\s+(?:spätestens|spaetestens|zum)?|frist(?:\s+bis)?|"
    r"fällig\s+(?:am|bis)?|faellig\s+(?:am|bis)?|zahlbar\s+bis|zahlung\s+bis)"
    r"\s*[:\-]?\s*"
    r"(20\d{2}-\d{2}-\d{2}|\d{1,2}\.\d{1,2}\.20\d{2}|\d{1,2}/\d{1,2}/20\d{2})",
    re.IGNORECASE,
)
_RELATIVE_DAYS_RE = re.compile(
    r"(?:innerhalb\s+von|within)\s+(\d{1,3})\s+(?:tagen|tage|days)",
    re.IGNORECASE,
)
_EXPLICIT_PAGE_RE = re.compile(
    r"\b(?:page|seite|pg\.?)\s*(\d{1,3})\s*(?:of|von|/)\s*(\d{1,3})\b",
    re.IGNORECASE,
)
_SHORT_PAGE_RE = re.compile(r"(?:^|[\s(\[])(\d{1,2})\s*/\s*(\d{1,2})(?:$|[\s)\]])")
_MULTI_SPACE_RE = re.compile(r"\s+")
_SAFE_SEGMENT_RE = re.compile(r"[^A-Za-z0-9]+")
_INVOICE_LINE_RE = re.compile(
    r"\b(?:invoice|rechnung|mahnung|bescheid|steuerbescheid|policy|statement|notice|reminder)"
    r"[^\n]{0,40}",
    re.IGNORECASE,
)

_UMLAUT_MAP = str.maketrans(
    {
        "ä": "ae",
        "ö": "oe",
        "ü": "ue",
        "ß": "ss",
        "Ä": "Ae",
        "Ö": "Oe",
        "Ü": "Ue",
    }
)

_TRIAGE_SYSTEM_PROMPT = (
    "You are Focus OS, an ADHD-friendly calm letter triage assistant. "
    "Analyze OCR text from a scanned physical letter or document and return ONLY strict JSON: "
    '{"title": str, "sender": str, "category": str, "doc_date": "YYYY-MM-DD", '
    '"deadline": "YYYY-MM-DD" or null, "summary": str, "action_required": str, '
    '"first_step": str, "confidence": float}. '
    "Allowed categories: Insurance, Tax, Finance, Health, Housing, Utilities, Work, General. "
    "Keep summary to 1-2 calm plain-language sentences. "
    "Make first_step a concrete 2-minute starting step."
)


class DocumentNotFoundError(LookupError):
    """Raised when a requested document ID does not exist."""


class InvalidDocumentImageError(ValueError):
    """Raised when uploaded bytes are empty or cannot be decoded as an image."""


@dataclass(slots=True)
class ClassificationResult:
    """Structured triage metadata extracted from a scanned document."""

    title: str
    sender: str
    category: str
    doc_date: str
    deadline: str | None
    summary: str
    action_required: str
    first_step: str
    confidence: float
    provider_used: str


def _safe_filename_segment(text: str, *, max_len: int = 40, fallback: str = "Document") -> str:
    transliterated = text.translate(_UMLAUT_MAP)
    cleaned = _SAFE_SEGMENT_RE.sub("-", transliterated).strip("-")
    if not cleaned:
        return fallback
    return cleaned[:max_len].strip("-") or fallback


def _normalize_category(raw: str | None) -> str | None:
    if not raw or not raw.strip():
        return None
    low = raw.strip().lower()
    for cat in DOCUMENT_CATEGORIES:
        if cat.lower() == low:
            return cat
    return None


def _normalize_date_str(raw: str) -> str | None:
    iso = _ISO_DATE_RE.search(raw)
    if iso:
        return iso.group(0)
    de = _DE_DATE_RE.search(raw)
    if de:
        day, month, year = int(de.group(1)), int(de.group(2)), int(de.group(3))
        try:
            return datetime(year, month, day, tzinfo=UTC).strftime("%Y-%m-%d")
        except ValueError:
            return None
    us = _US_DATE_RE.search(raw)
    if us:
        month, day, year = int(us.group(1)), int(us.group(2)), int(us.group(3))
        try:
            return datetime(year, month, day, tzinfo=UTC).strftime("%Y-%m-%d")
        except ValueError:
            return None
    return None


def _order_quad_points(pts: np.ndarray) -> np.ndarray:
    """Order 4 polygon corners as [top-left, top-right, bottom-right, bottom-left]."""
    rect = np.zeros((4, 2), dtype=np.float32)
    s = pts.sum(axis=1)
    rect[0] = pts[int(np.argmin(s))]
    rect[2] = pts[int(np.argmax(s))]
    diff = np.diff(pts, axis=1)
    rect[1] = pts[int(np.argmin(diff))]
    rect[3] = pts[int(np.argmax(diff))]
    return rect


def _quad_is_roughly_rectangular(ordered: np.ndarray) -> bool:
    for i in range(4):
        p_prev = ordered[(i - 1) % 4]
        p_curr = ordered[i]
        p_next = ordered[(i + 1) % 4]
        v1 = p_prev - p_curr
        v2 = p_next - p_curr
        denom = float(np.linalg.norm(v1) * np.linalg.norm(v2))
        if denom < 1e-6:
            return False
        cos_angle = abs(float(np.dot(v1, v2)) / denom)
        if cos_angle > 0.45:
            return False
    return True


def _safe_perspective_crop(bgr: np.ndarray) -> np.ndarray:
    """Warp a clean 4-point page quad only if it spans 25%-95% of frame and looks rectangular."""
    h, w = bgr.shape[:2]
    max_dim = max(h, w)
    if max_dim < 200:
        return bgr

    scale = min(1.0, 1000.0 / float(max_dim))
    if scale < 1.0:
        small = cv2.resize(
            bgr,
            (max(1, int(w * scale)), max(1, int(h * scale))),
            interpolation=cv2.INTER_AREA,
        )
    else:
        small = bgr

    sh, sw = small.shape[:2]
    total_area = float(sh * sw)
    gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
    blurred = cv2.GaussianBlur(gray, (5, 5), 0)
    edges = cv2.Canny(blurred, 50, 150)
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (3, 3))
    closed = cv2.dilate(edges, kernel, iterations=1)

    contours, _ = cv2.findContours(closed, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not contours:
        return bgr

    candidates = sorted(contours, key=cv2.contourArea, reverse=True)[:5]
    for contour in candidates:
        area = float(cv2.contourArea(contour))
        if area < 0.25 * total_area or area > 0.95 * total_area:
            continue
        peri = cv2.arcLength(contour, True)
        approx = cv2.approxPolyDP(contour, 0.02 * peri, True)
        if len(approx) != 4 or not cv2.isContourConvex(approx):
            continue
        quad_small = approx.reshape(4, 2).astype(np.float32)
        ordered_small = _order_quad_points(quad_small)
        if not _quad_is_roughly_rectangular(ordered_small):
            continue
        ordered = ordered_small / scale
        tl, tr, br, bl = ordered
        width_top = float(np.linalg.norm(tr - tl))
        width_bot = float(np.linalg.norm(br - bl))
        height_left = float(np.linalg.norm(bl - tl))
        height_right = float(np.linalg.norm(br - tr))
        max_w = int(round(max(width_top, width_bot)))
        max_h = int(round(max(height_left, height_right)))
        if max_w < int(w * 0.35) or max_h < int(h * 0.35):
            continue
        dst = np.array(
            [[0, 0], [max_w - 1, 0], [max_w - 1, max_h - 1], [0, max_h - 1]],
            dtype=np.float32,
        )
        matrix = cv2.getPerspectiveTransform(ordered, dst)
        return cv2.warpPerspective(
            bgr,
            matrix,
            (max_w, max_h),
            flags=cv2.INTER_CUBIC,
            borderMode=cv2.BORDER_REPLICATE,
        )
    return bgr


def _gentle_deskew(bgr: np.ndarray) -> np.ndarray:
    """Correct small page tilt cleanly (only when detected skew is in 0.6..15 degrees)."""
    h, w = bgr.shape[:2]
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    blurred = cv2.GaussianBlur(gray, (5, 5), 0)
    _, thresh = cv2.threshold(blurred, 0, 255, cv2.THRESH_BINARY_INV | cv2.THRESH_OTSU)

    fg_ratio = float(np.count_nonzero(thresh)) / float(max(1, h * w))
    if fg_ratio < 0.002 or fg_ratio > 0.65:
        return bgr

    # Group adjacent characters horizontally so minAreaRect tracks text lines cleanly.
    line_kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (max(9, w // 60), 3))
    grouped = cv2.dilate(thresh, line_kernel, iterations=1)
    pts = cv2.findNonZero(grouped)
    if pts is None or len(pts) < 40:
        return bgr

    rect = cv2.minAreaRect(pts)
    angle = float(rect[-1])
    if angle > 45.0:
        angle -= 90.0
    elif angle < -45.0:
        angle += 90.0

    if not (0.6 <= abs(angle) <= 15.0):
        return bgr

    center = (w / 2.0, h / 2.0)
    rot_mat = cv2.getRotationMatrix2D(center, angle, 1.0)
    return cv2.warpAffine(
        bgr,
        rot_mat,
        (w, h),
        flags=cv2.INTER_CUBIC,
        borderMode=cv2.BORDER_CONSTANT,
        borderValue=(255, 255, 255),
    )


def _estimate_background(gray: np.ndarray) -> np.ndarray:
    """Fast smooth background illumination estimate for removing phone-photo shadows."""
    h, w = gray.shape[:2]
    ds_w = max(1, w // 4)
    ds_h = max(1, h // 4)
    small = cv2.resize(gray, (ds_w, ds_h), interpolation=cv2.INTER_AREA)
    dilate_k = max(5, min(15, (min(ds_h, ds_w) // 30) | 1))
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (dilate_k, dilate_k))
    dilated = cv2.dilate(small, kernel)
    sigma = float(max(7, min(25, min(ds_h, ds_w) // 12)))
    bg_small = cv2.GaussianBlur(dilated, (0, 0), sigmaX=sigma, sigmaY=sigma)
    bg = cv2.resize(bg_small, (w, h), interpolation=cv2.INTER_LINEAR)
    return np.maximum(bg, 1).astype(np.uint8)


def _enhance_bw(bgr: np.ndarray) -> Image.Image:
    """Produce a shadow-free, crisp white-paper / dark-ink grayscale scan."""
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    bg = _estimate_background(gray)
    normalized = cv2.divide(gray, bg, scale=255)

    p_low, p_high = np.percentile(normalized, (2.0, 98.0))
    if (p_high - p_low) < 8.0:
        return Image.fromarray(normalized, mode="L")

    low = float(min(p_low, 80.0))
    high = float(max(low + 20.0, min(p_high, 240.0)))
    stretched = np.clip((normalized.astype(np.float32) - low) * (255.0 / (high - low)), 0, 255)
    stretched_u8 = stretched.astype(np.uint8)

    # Blend clean contrast-stretched grayscale with adaptive threshold so ink is razor-sharp
    # while preserving antialiased strokes for both human readability and Tesseract OCR.
    block_size = max(15, min(41, (min(gray.shape[:2]) // 24) | 1))
    adaptive = cv2.adaptiveThreshold(
        stretched_u8,
        255,
        cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
        cv2.THRESH_BINARY,
        block_size,
        14,
    )
    crisp = cv2.addWeighted(stretched_u8, 0.72, adaptive, 0.28, 0)
    # Push near-white paper grain cleanly to pure white.
    crisp = np.where(crisp >= 232, 255, crisp).astype(np.uint8)
    return Image.fromarray(crisp, mode="L")


def _enhance_color(bgr: np.ndarray) -> Image.Image:
    """Apply clean shadow-balanced LAB contrast enhancement while retaining color."""
    lab = cv2.cvtColor(bgr, cv2.COLOR_BGR2LAB)
    l_chan, a_chan, b_chan = cv2.split(lab)
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
    l_enhanced = clahe.apply(l_chan)
    merged = cv2.merge((l_enhanced, a_chan, b_chan))
    rgb = cv2.cvtColor(merged, cv2.COLOR_LAB2RGB)
    return Image.fromarray(rgb, mode="RGB")


def enhance_document_page(image_bytes: bytes, bw_mode: bool = True) -> Image.Image:
    """Decode, EXIF-orient, safely crop/deskew, and enhance a document photo."""
    if not image_bytes:
        raise InvalidDocumentImageError("Uploaded image is empty.")
    if len(image_bytes) > MAX_IMAGE_BYTES:
        raise InvalidDocumentImageError("Uploaded image exceeds 50 MB limit.")

    try:
        with Image.open(io.BytesIO(image_bytes)) as opened:
            opened.load()
            transposed = ImageOps.exif_transpose(opened)
            img = (transposed if transposed is not None else opened).convert("RGB")
    except (OSError, ValueError, Image.DecompressionBombError) as exc:
        raise InvalidDocumentImageError(f"Invalid image data: {exc}") from exc

    rgb = np.asarray(img, dtype=np.uint8)
    bgr = cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
    cropped = _safe_perspective_crop(bgr)
    deskewed = _gentle_deskew(cropped)
    if bw_mode:
        return _enhance_bw(deskewed)
    return _enhance_color(deskewed)


def _detect_tesseract() -> tuple[str | None, str]:
    binary = shutil.which("tesseract")
    if binary is None:
        return None, ""
    try:
        proc = subprocess.run(
            [binary, "--list-langs"],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return binary, "eng"

    langs: set[str] = set()
    for line in proc.stdout.splitlines():
        token = line.strip().lower()
        if not token or token.startswith("list of available"):
            continue
        langs.add(token)

    if "eng" in langs and "deu" in langs:
        return binary, "eng+deu"
    if "deu" in langs:
        return binary, "deu"
    return binary, "eng"


def _extract_page_marker(text: str) -> tuple[int, int] | None:
    explicit = _EXPLICIT_PAGE_RE.search(text)
    if explicit:
        cur, total = int(explicit.group(1)), int(explicit.group(2))
        if 1 <= cur <= total <= 200:
            return cur, total
    for match in _SHORT_PAGE_RE.finditer(text):
        cur, total = int(match.group(1)), int(match.group(2))
        if 2 <= total <= 50 and 1 <= cur <= total:
            return cur, total
    return None


def _sort_ocr_pages(
    items: list[tuple[int, Path, str]],
) -> list[tuple[int, Path, str]]:
    """Reorder pages by explicit 'Page X of Y' / 'Seite X von Y' markers when present."""
    if len(items) < 2:
        return items
    marked: list[tuple[int, int, int, Path, str]] = []
    unmarked: list[tuple[int, Path, str]] = []
    for orig_idx, pdf_file, text in items:
        marker = _extract_page_marker(text)
        if marker is not None:
            marked.append((marker[0], marker[1], orig_idx, pdf_file, text))
        else:
            unmarked.append((orig_idx, pdf_file, text))

    if len(marked) < 2:
        return items

    page_numbers = [m[0] for m in marked]
    if len(set(page_numbers)) != len(page_numbers):
        return items

    marked.sort(key=lambda m: (m[0], m[2]))
    reordered = [(m[2], m[3], m[4]) for m in marked]
    reordered.extend(unmarked)
    return reordered


def _atomic_write_bytes(target: Path, data: bytes) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp_path: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            dir=str(target.parent),
            prefix=".focus_doc_",
            suffix=".tmp",
            delete=False,
        ) as tmp:
            tmp_path = tmp.name
            tmp.write(data)
            tmp.flush()
            os.fsync(tmp.fileno())
        os.replace(tmp_path, target)
        tmp_path = None
    finally:
        if tmp_path is not None:
            with contextlib.suppress(OSError):
                os.unlink(tmp_path)


def _write_pillow_pdf(pages: list[Image.Image], output_pdf: Path) -> None:
    output_pdf.parent.mkdir(parents=True, exist_ok=True)
    buf = io.BytesIO()
    first = pages[0]
    rest = pages[1:]
    first.save(buf, format="PDF", save_all=True, append_images=rest, resolution=150.0)
    _atomic_write_bytes(output_pdf, buf.getvalue())


def build_searchable_pdf(pages: list[Image.Image], output_pdf: Path) -> tuple[str, str]:
    """Generate a multi-page searchable PDF via Tesseract + pypdf, or Pillow fallback."""
    if not pages:
        raise ValueError("Cannot build a PDF from zero pages.")

    binary, langs = _detect_tesseract()
    if binary is not None:
        try:
            with tempfile.TemporaryDirectory(prefix="focus_ocr_") as tmp_dir_str:
                tmp_dir = Path(tmp_dir_str)
                page_results: list[tuple[int, Path, str]] = []
                for idx, page in enumerate(pages):
                    img_path = tmp_dir / f"page_{idx:03d}.png"
                    out_base = tmp_dir / f"out_{idx:03d}"
                    page.save(img_path, format="PNG", dpi=(200, 200))
                    proc = subprocess.run(
                        [binary, str(img_path), str(out_base), "-l", langs, "pdf", "txt"],
                        capture_output=True,
                        text=True,
                        timeout=60,
                        check=False,
                    )
                    pdf_part = out_base.with_suffix(".pdf")
                    txt_part = out_base.with_suffix(".txt")
                    if proc.returncode != 0 or not pdf_part.is_file():
                        raise RuntimeError(
                            f"tesseract exited with {proc.returncode}: {proc.stderr.strip()}"
                        )
                    page_text = (
                        txt_part.read_text(encoding="utf-8", errors="replace").strip()
                        if txt_part.is_file()
                        else ""
                    )
                    page_results.append((idx, pdf_part, page_text))

                ordered = _sort_ocr_pages(page_results)
                writer = PdfWriter()
                texts: list[str] = []
                for _, pdf_part, page_text in ordered:
                    writer.append(str(pdf_part))
                    if page_text:
                        texts.append(page_text)

                buf = io.BytesIO()
                writer.write(buf)
                _atomic_write_bytes(output_pdf, buf.getvalue())
                combined = "\n\n---\n\n".join(texts).strip()
                return combined, "tesseract"
        except (OSError, subprocess.SubprocessError, RuntimeError):
            pass

    _write_pillow_pdf(pages, output_pdf)
    return "", "pillow-only"


def _save_preview(page_one: Image.Image, preview_path: Path) -> Path:
    preview = page_one.copy()
    if preview.width > PREVIEW_MAX_WIDTH:
        ratio = PREVIEW_MAX_WIDTH / float(preview.width)
        new_h = max(1, int(round(preview.height * ratio)))
        preview = preview.resize((PREVIEW_MAX_WIDTH, new_h), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    preview.save(buf, format="PNG")
    _atomic_write_bytes(preview_path, buf.getvalue())
    return preview_path


def _extract_sender(ocr_text: str, title_hint: str) -> str:
    lines = [line.strip() for line in ocr_text.splitlines() if line.strip()]
    top_lines = lines[:8]

    for line in top_lines:
        cleaned = _MULTI_SPACE_RE.sub(" ", line).strip(" -:|,.")
        if len(cleaned) < 3 or len(cleaned) > 70:
            continue
        low = cleaned.lower()
        if any(
            skip in low
            for skip in (
                "page ",
                "seite ",
                "dear ",
                "sehr geehrte",
                "hello ",
                "date:",
                "datum:",
            )
        ):
            continue
        if _normalize_date_str(cleaned) == cleaned:
            continue
        if any(hint in low for hint in _ORG_HINTS):
            return cleaned[:60]

    for line in top_lines:
        cleaned = _MULTI_SPACE_RE.sub(" ", line).strip(" -:|,.")
        if len(cleaned) < 3 or len(cleaned) > 60:
            continue
        alpha_chars = [c for c in cleaned if c.isalpha()]
        if len(alpha_chars) < 3:
            continue
        low = cleaned.lower()
        if low.startswith(("page ", "seite ", "dear ", "sehr geehrte", "invoice", "rechnung")):
            continue
        return cleaned

    if title_hint.strip():
        return title_hint.strip()[:60]
    return "Document"


def _extract_category(ocr_text: str, title_hint: str) -> tuple[str, bool]:
    haystack = f"{title_hint}\n{ocr_text}".lower()
    best_cat = "General"
    best_score = 0
    for cat, keywords in _CATEGORY_KEYWORDS.items():
        score = sum(1 for kw in keywords if kw in haystack)
        if score > best_score:
            best_score = score
            best_cat = cat
    return best_cat, best_score > 0


def _extract_deadline(ocr_text: str, doc_date: str) -> str | None:
    cue = _DEADLINE_CUE_RE.search(ocr_text)
    if cue:
        parsed = _normalize_date_str(cue.group(1))
        if parsed:
            return parsed

    rel = _RELATIVE_DAYS_RE.search(ocr_text)
    if rel:
        days = int(rel.group(1))
        if 1 <= days <= 365:
            try:
                base = datetime.strptime(doc_date, "%Y-%m-%d").replace(tzinfo=UTC)
                return (base + timedelta(days=days)).strftime("%Y-%m-%d")
            except ValueError:
                pass
    return None


def _extract_doc_date(ocr_text: str, deadline: str | None) -> str:
    dates: list[str] = []
    for line in ocr_text.splitlines():
        if _DEADLINE_CUE_RE.search(line):
            continue
        found = _normalize_date_str(line)
        if found and found not in dates:
            dates.append(found)
    for d in dates:
        if d != deadline:
            return d
    return today_utc_date()


def _extract_title(ocr_text: str, title_hint: str, sender: str, category: str) -> str:
    if title_hint.strip():
        return _MULTI_SPACE_RE.sub(" ", title_hint.strip())[:140]
    match = _INVOICE_LINE_RE.search(ocr_text)
    if match:
        candidate = _MULTI_SPACE_RE.sub(" ", match.group(0)).strip(" -:|,.")
        if 4 <= len(candidate) <= 100:
            return candidate
    if sender != "Document":
        return f"{sender} {category}"
    return f"{category} Document"


def _text_needs_action(ocr_text: str, deadline: str | None) -> bool:
    if deadline is not None:
        return True
    low = ocr_text.lower()
    return any(kw in low for kw in _ACTION_KEYWORDS)


def _classify_heuristic(
    ocr_text: str,
    title_hint: str,
    category_override: str | None,
) -> ClassificationResult:
    cleaned_ocr = ocr_text.strip()
    detected_cat, matched_cat = _extract_category(cleaned_ocr, title_hint)
    override_cat = _normalize_category(category_override)
    category = override_cat or detected_cat
    sender = _extract_sender(cleaned_ocr, title_hint)

    provisional_deadline = _extract_deadline(cleaned_ocr, today_utc_date())
    doc_date = _extract_doc_date(cleaned_ocr, provisional_deadline)
    deadline = _extract_deadline(cleaned_ocr, doc_date)
    title = _extract_title(cleaned_ocr, title_hint, sender, category)

    needs_action = _text_needs_action(cleaned_ocr, deadline)
    if deadline:
        summary = (
            f"{sender} sent a {category.lower()} letter ({title}). "
            f"It lists a deadline of {deadline}."
        )
        action_required = f"Review and handle before {deadline} (pay, reply, or confirm details)."
        first_step = (
            f"Open the filed PDF and verify the reference number and {deadline} deadline "
            "before taking action."
        )
    elif needs_action:
        summary = (
            f"{sender} sent a {category.lower()} letter ({title}) "
            "that appears to request follow-up."
        )
        action_required = (
            "Review the letter and complete the requested payment, signature, or reply."
        )
        first_step = "Open the filed PDF and highlight the single sentence asking for action."
    else:
        summary = (
            f"{sender} sent a {category.lower()} document ({title}). "
            "No urgent deadline was detected."
        )
        action_required = "No urgent action detected — filed for your records."
        first_step = "Skim page 1 of the filed PDF once to confirm no response is needed."

    has_clear_ocr = len(cleaned_ocr) >= 15
    has_clear_cat = override_cat is not None or matched_cat
    confidence = 0.90 if (has_clear_ocr and has_clear_cat) else 0.65

    return ClassificationResult(
        title=title,
        sender=sender,
        category=category,
        doc_date=doc_date,
        deadline=deadline,
        summary=summary,
        action_required=action_required,
        first_step=first_step,
        confidence=confidence,
        provider_used="heuristic",
    )


def _extract_json_object(text: str) -> dict[str, Any]:
    stripped = text.strip()
    if stripped.startswith("```"):
        stripped = re.sub(r"^```(?:json)?\s*", "", stripped)
        stripped = re.sub(r"\s*```$", "", stripped)
    start = stripped.find("{")
    end = stripped.rfind("}")
    if start == -1 or end <= start:
        raise ValueError("No JSON object found in LLM response.")
    loaded = json.loads(stripped[start : end + 1])
    if not isinstance(loaded, dict):
        raise ValueError("LLM JSON payload must be an object.")
    return loaded


def _validate_llm_classification(
    data: dict[str, Any],
    *,
    ocr_text: str,
    title_hint: str,
    category_override: str | None,
    provider_name: str,
) -> ClassificationResult:
    fallback = _classify_heuristic(ocr_text, title_hint, category_override)
    override_cat = _normalize_category(category_override)
    raw_cat = _normalize_category(str(data.get("category", "")))
    category = override_cat or raw_cat or fallback.category

    raw_date = str(data.get("doc_date") or "")
    doc_date = _normalize_date_str(raw_date) or fallback.doc_date
    raw_deadline = data.get("deadline")
    deadline = _normalize_date_str(str(raw_deadline)) if raw_deadline else fallback.deadline

    raw_conf = data.get("confidence", fallback.confidence)
    try:
        conf = max(0.0, min(1.0, float(raw_conf)))
    except (TypeError, ValueError):
        conf = fallback.confidence
    if len(ocr_text.strip()) < 15:
        conf = min(conf, 0.65)

    return ClassificationResult(
        title=str(data.get("title") or "").strip()[:140] or fallback.title,
        sender=str(data.get("sender") or "").strip()[:60] or fallback.sender,
        category=category,
        doc_date=doc_date,
        deadline=deadline,
        summary=str(data.get("summary") or "").strip() or fallback.summary,
        action_required=str(data.get("action_required") or "").strip() or fallback.action_required,
        first_step=str(data.get("first_step") or "").strip() or fallback.first_step,
        confidence=conf,
        provider_used=provider_name,
    )


def _call_anthropic_proxy(
    ocr_text: str,
    title_hint: str,
    settings: Settings,
) -> dict[str, Any]:
    if not settings.llm_proxy_url:
        raise ValueError("No llm_proxy_url configured.")
    prompt = f"Title hint: {title_hint or '(none)'}\n\nOCR text:\n{ocr_text[:6000]}"
    resp = httpx.post(
        settings.llm_proxy_url,
        json={
            "model": settings.llm_model,
            "max_tokens": 512,
            "system": _TRIAGE_SYSTEM_PROMPT,
            "messages": [{"role": "user", "content": prompt}],
        },
        timeout=min(settings.llm_timeout_seconds, 10.0),
    )
    resp.raise_for_status()
    payload = resp.json()
    blocks = payload.get("content", [])
    text = "\n".join(
        str(b.get("text", ""))
        for b in blocks
        if isinstance(b, dict) and b.get("type") == "text"
    )
    return _extract_json_object(text)


def _call_gemini(
    ocr_text: str,
    title_hint: str,
    settings: Settings,
) -> dict[str, Any]:
    if not settings.gemini_api_key:
        raise ValueError("No gemini_api_key configured.")
    prompt = f"Title hint: {title_hint or '(none)'}\n\nOCR text:\n{ocr_text[:6000]}"
    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{settings.gemini_model}:generateContent"
    )
    resp = httpx.post(
        url,
        params={"key": settings.gemini_api_key},
        json={
            "systemInstruction": {"parts": [{"text": _TRIAGE_SYSTEM_PROMPT}]},
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"responseMimeType": "application/json"},
        },
        timeout=min(settings.llm_timeout_seconds, 10.0),
    )
    resp.raise_for_status()
    payload = resp.json()
    text = str(payload["candidates"][0]["content"]["parts"][0]["text"])
    return _extract_json_object(text)


def classify_document(
    ocr_text: str,
    title_hint: str,
    category_override: str | None,
    settings: Settings,
) -> ClassificationResult:
    """Classify OCR text via configured LLM provider with offline DE+EN heuristic fallback."""
    provider = settings.llm_provider
    if provider != "heuristic" and len(ocr_text.strip()) >= 15:
        attempts: list[tuple[str, Any]] = []
        if provider == "anthropic_proxy":
            attempts = [("anthropic_proxy", _call_anthropic_proxy)]
        elif provider == "gemini":
            attempts = [("gemini", _call_gemini)]
        elif provider == "auto":
            attempts = [
                ("anthropic_proxy", _call_anthropic_proxy),
                ("gemini", _call_gemini),
            ]
        for name, fn in attempts:
            try:
                raw = fn(ocr_text, title_hint, settings)
                return _validate_llm_classification(
                    raw,
                    ocr_text=ocr_text,
                    title_hint=title_hint,
                    category_override=category_override,
                    provider_name=name,
                )
            except (httpx.HTTPError, KeyError, IndexError, ValueError, TypeError):
                continue

    return _classify_heuristic(ocr_text, title_hint, category_override)


def _unique_filing_targets(
    output_dir: Path,
    doc_date: str,
    category: str,
    sender: str,
    title: str,
) -> tuple[Path, str]:
    """Return collision-free PDF output path and matching Vault note stem."""
    year = doc_date[:4] if re.match(r"^\d{4}", doc_date) else today_utc_date()[:4]
    safe_sender = _safe_filename_segment(sender, max_len=32, fallback="Document")
    safe_slug = _safe_filename_segment(title, max_len=40, fallback="letter")
    base_stem = f"{doc_date}_{safe_sender}_{safe_slug}"
    category_dir = output_dir / year / category
    category_dir.mkdir(parents=True, exist_ok=True)

    stem = base_stem
    counter = 2
    while (category_dir / f"{stem}.pdf").exists():
        stem = f"{base_stem}-{counter}"
        counter += 1
    return category_dir / f"{stem}.pdf", stem


def _write_vault_note(
    db: Database,
    settings: Settings,
    *,
    doc_id: str,
    stem: str,
    meta: ClassificationResult,
    page_count: int,
    ocr_engine: str,
    ocr_text: str,
    pdf_path: Path,
    source: str,
) -> str | None:
    try:
        vault = VaultService(db, settings)
        rel_path = f"Focus/Documents/{stem}.md"
        cat_tag = meta.category.lower()
        deadline_line = meta.deadline if meta.deadline else "null"
        ocr_section = ocr_text.strip() if ocr_text.strip() else "_(no OCR text extracted)_"
        markdown = (
            "---\n"
            "type: document\n"
            f"document_id: {doc_id}\n"
            f"title: {json.dumps(meta.title, ensure_ascii=False)}\n"
            f"sender: {json.dumps(meta.sender, ensure_ascii=False)}\n"
            f"category: {meta.category}\n"
            f"doc_date: {meta.doc_date}\n"
            f"deadline: {deadline_line}\n"
            f"confidence: {meta.confidence:.2f}\n"
            f"page_count: {page_count}\n"
            f"ocr_engine: {ocr_engine}\n"
            f"source: {source}\n"
            f"pdf_path: {json.dumps(str(pdf_path), ensure_ascii=False)}\n"
            f"tags: [document, {cat_tag}]\n"
            "---\n\n"
            f"# {meta.title}\n\n"
            f"## Summary\n\n{meta.summary}\n\n"
            f"## Action Required\n\n{meta.action_required}\n\n"
            f"## First Step (2 min)\n\n{meta.first_step}\n\n"
            "## Filing Details\n\n"
            f"- **Sender:** {meta.sender}\n"
            f"- **Category:** {meta.category}\n"
            f"- **Date:** {meta.doc_date}\n"
            f"- **Deadline:** {meta.deadline or 'None detected'}\n"
            f"- **Pages:** {page_count}\n"
            f"- **OCR Engine:** `{ocr_engine}`\n"
            f"- **PDF:** `{pdf_path}`\n\n"
            f"## OCR Text\n\n{ocr_section}\n"
        )
        note = vault.append_note(rel_path, markdown)
        return note.rel_path
    except (OSError, ValueError):
        return None


def _row_to_document(row: sqlite3.Row) -> DocumentOut:
    doc_id = str(row["id"])
    ocr_text = str(row["ocr_text"] or "")
    excerpt = ocr_text.strip()
    if len(excerpt) > OCR_EXCERPT_MAX_CHARS:
        excerpt = excerpt[: OCR_EXCERPT_MAX_CHARS - 3].rstrip() + "..."
    preview_path = row["preview_path"]
    return DocumentOut(
        id=doc_id,
        title=str(row["title"]),
        sender=str(row["sender"]),
        category=str(row["category"]),
        doc_date=str(row["doc_date"]),
        summary=str(row["summary"]),
        action_required=str(row["action_required"]),
        deadline=str(row["deadline"]) if row["deadline"] is not None else None,
        first_step=str(row["first_step"]),
        confidence=float(row["confidence"]),
        page_count=int(row["page_count"]),
        ocr_engine=str(row["ocr_engine"]),
        ocr_excerpt=excerpt,
        pdf_path=str(row["pdf_path"]),
        pdf_url=f"/api/v1/documents/{doc_id}/pdf",
        preview_url=f"/api/v1/documents/{doc_id}/preview" if preview_path else None,
        vault_path=str(row["vault_path"]) if row["vault_path"] is not None else None,
        task_id=str(row["task_id"]) if row["task_id"] is not None else None,
        approval_id=str(row["approval_id"]) if row["approval_id"] is not None else None,
        source=str(row["source"]),
        created_at=str(row["created_at"]),
    )


def resolve_document_file(raw_path: str | None, settings: Settings) -> Path | None:
    """Resolve a document artifact path strictly inside settings.documents_output_dir."""
    if not raw_path:
        return None
    output_root = settings.documents_output_dir.resolve(strict=False)
    candidate = Path(raw_path).resolve(strict=False)
    if not candidate.is_relative_to(output_root) or not candidate.is_file():
        return None
    return candidate


def ingest_document_pages(
    db: Database,
    settings: Settings,
    pages_bytes: list[bytes],
    *,
    title_hint: str = "",
    category_override: str | None = None,
    bw_mode: bool = True,
    source: str = "upload",
) -> DocumentOut:
    """Enhance pages, build OCR PDF + preview, triage, file, and wire Vault/Task/A4."""
    if not pages_bytes:
        raise InvalidDocumentImageError("At least one image page is required.")

    enhanced_pages = [enhance_document_page(raw, bw_mode=bw_mode) for raw in pages_bytes]
    doc_id = f"doc_{uuid.uuid4().hex[:12]}"
    created_at = utc_now_iso()

    settings.documents_output_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        dir=str(settings.documents_output_dir),
        prefix=".staging_",
        suffix=".pdf",
        delete=False,
    ) as tmp_pdf:
        staging_pdf = Path(tmp_pdf.name)

    try:
        ocr_text, ocr_engine = build_searchable_pdf(enhanced_pages, staging_pdf)
        meta = classify_document(ocr_text, title_hint, category_override, settings)
        final_pdf, stem = _unique_filing_targets(
            settings.documents_output_dir,
            meta.doc_date,
            meta.category,
            meta.sender,
            meta.title,
        )
        os.replace(staging_pdf, final_pdf)
    except Exception:
        with contextlib.suppress(OSError):
            staging_pdf.unlink(missing_ok=True)
        raise

    preview_path = settings.documents_output_dir / PREVIEW_SUBDIR / f"{doc_id}.png"
    _save_preview(enhanced_pages[0], preview_path)

    vault_path = _write_vault_note(
        db,
        settings,
        doc_id=doc_id,
        stem=stem,
        meta=meta,
        page_count=len(enhanced_pages),
        ocr_engine=ocr_engine,
        ocr_text=ocr_text,
        pdf_path=final_pdf,
        source=source,
    )

    task_id: str | None = None
    if _text_needs_action(ocr_text, meta.deadline):
        task = create_task(
            db,
            TaskCreate(
                title=f"Handle {meta.sender}: {meta.title}"[:240],
                notes=(
                    f"{meta.summary}\n\n"
                    f"Action: {meta.action_required}\n"
                    f"PDF: {final_pdf}"
                ),
                est_minutes=15,
                buffer_minutes=5,
                first_step=meta.first_step,
                due_at=meta.deadline,
                vault_path=vault_path,
            ),
        )
        task_id = task.id

    approval_id: str | None = None
    if meta.confidence < settings.documents_auto_approve_threshold:
        approval = create_approval(
            db,
            ApprovalCreate(
                kind="document_filing",
                title=f"Verify filed document: {meta.title}"[:240],
                summary=meta.summary,
                payload={
                    "document_id": doc_id,
                    "category": meta.category,
                    "sender": meta.sender,
                    "pdf_path": str(final_pdf),
                    "deadline": meta.deadline,
                },
                preview_paths=[str(preview_path)],
            ),
        )
        approval_id = approval.id

    with db.connect() as conn:
        conn.execute(
            """
            INSERT INTO documents (
                id, title, sender, category, doc_date, summary, action_required,
                deadline, first_step, confidence, page_count, ocr_engine, ocr_text,
                pdf_path, preview_path, vault_path, task_id, approval_id, source, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                doc_id,
                meta.title,
                meta.sender,
                meta.category,
                meta.doc_date,
                meta.summary,
                meta.action_required,
                meta.deadline,
                meta.first_step,
                meta.confidence,
                len(enhanced_pages),
                ocr_engine,
                ocr_text,
                str(final_pdf),
                str(preview_path),
                vault_path,
                task_id,
                approval_id,
                source,
                created_at,
            ),
        )
        row = conn.execute("SELECT * FROM documents WHERE id = ?", (doc_id,)).fetchone()
    return _row_to_document(row)


def list_documents(
    db: Database,
    *,
    category: str | None = None,
    limit: int = 30,
) -> list[DocumentOut]:
    """List processed documents ordered newest first with optional category filter."""
    capped = max(1, min(limit, 200))
    clauses: list[str] = []
    params: list[object] = []
    if category and category.strip():
        clauses.append("LOWER(category) = LOWER(?)")
        params.append(category.strip())
    query = "SELECT * FROM documents"
    if clauses:
        query += " WHERE " + " AND ".join(clauses)
    query += " ORDER BY created_at DESC, rowid DESC LIMIT ?"
    params.append(capped)
    with db.connect() as conn:
        rows = conn.execute(query, params).fetchall()
    return [_row_to_document(row) for row in rows]


def get_document_row(db: Database, doc_id: str) -> sqlite3.Row | None:
    """Fetch raw SQLite row for a document ID (for path-jailed file serving)."""
    with db.connect() as conn:
        return conn.execute("SELECT * FROM documents WHERE id = ?", (doc_id,)).fetchone()


def get_document(db: Database, doc_id: str) -> DocumentOut | None:
    """Fetch a processed document by ID, or None if not found."""
    row = get_document_row(db, doc_id)
    return _row_to_document(row) if row is not None else None


def delete_document(db: Database, settings: Settings, doc_id: str) -> bool:
    """Delete a document record and remove its jailed PDF/preview artifacts."""
    with db.connect() as conn:
        row = conn.execute(
            "SELECT pdf_path, preview_path FROM documents WHERE id = ?", (doc_id,)
        ).fetchone()
        if row is None:
            return False
        conn.execute("DELETE FROM documents WHERE id = ?", (doc_id,))

    for raw_path in (row["pdf_path"], row["preview_path"]):
        resolved = resolve_document_file(
            str(raw_path) if raw_path is not None else None, settings
        )
        if resolved is not None:
            with contextlib.suppress(OSError):
                resolved.unlink()
    return True


def _is_media_processed(db: Database, external_uuid: str) -> bool:
    with db.connect() as conn:
        row = conn.execute(
            "SELECT 1 FROM intake_media WHERE external_uuid = ? LIMIT 1",
            (external_uuid,),
        ).fetchone()
    return row is not None


def _record_intake_media(
    db: Database,
    *,
    source_album: str,
    external_uuid: str,
    batch_id: str,
    sha256: str,
    original_filename: str,
    result_vault_path: str | None,
    approval_id: str | None,
) -> None:
    now = utc_now_iso()
    media_id = f"med_{uuid.uuid4().hex[:12]}"
    with db.connect() as conn:
        conn.execute(
            """
            INSERT OR IGNORE INTO intake_media (
                id, source_album, external_uuid, batch_id, sha256, original_filename,
                state, result_vault_path, approval_id, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, 'processed', ?, ?, ?, ?)
            """,
            (
                media_id,
                source_album,
                external_uuid,
                batch_id,
                sha256,
                original_filename,
                result_vault_path,
                approval_id,
                now,
                now,
            ),
        )


def _group_by_timestamp_burst(
    items: list[tuple[float, str, bytes, str]],
    burst_seconds: int,
) -> list[list[tuple[float, str, bytes, str]]]:
    """Group sorted (timestamp, uuid, bytes, filename) tuples within burst_seconds."""
    if not items:
        return []
    ordered = sorted(items, key=lambda item: (item[0], item[3]))
    groups: list[list[tuple[float, str, bytes, str]]] = [[ordered[0]]]
    for item in ordered[1:]:
        prev_ts = groups[-1][-1][0]
        if (item[0] - prev_ts) <= float(max(0, burst_seconds)):
            groups[-1].append(item)
        else:
            groups.append([item])
    return groups


def _sync_inbox_folder(
    db: Database,
    settings: Settings,
) -> tuple[list[DocumentOut], int, list[str]]:
    inbox_dir = settings.documents_inbox_dir
    if not inbox_dir.exists() or not inbox_dir.is_dir():
        return [], 0, [f"Inbox folder does not exist yet: {inbox_dir}"]

    image_paths = [
        p
        for p in inbox_dir.iterdir()
        if p.is_file() and p.suffix.lower() in IMAGE_EXTENSIONS
    ]
    image_paths.sort(key=lambda p: (p.stat().st_mtime, p.name))

    pending: list[tuple[float, str, bytes, str]] = []
    skipped = 0
    for path in image_paths:
        try:
            raw = path.read_bytes()
            mtime = path.stat().st_mtime
        except OSError:
            continue
        digest = hashlib.sha256(raw).hexdigest()
        if _is_media_processed(db, digest):
            skipped += 1
            continue
        pending.append((mtime, digest, raw, path.name))

    notes: list[str] = []
    created: list[DocumentOut] = []
    for batch in _group_by_timestamp_burst(pending, settings.documents_burst_seconds):
        try:
            doc = ingest_document_pages(
                db,
                settings,
                [item[2] for item in batch],
                source="inbox_folder",
            )
        except InvalidDocumentImageError as exc:
            notes.append(f"Skipped invalid inbox batch ({batch[0][3]}): {exc}")
            skipped += len(batch)
            continue
        created.append(doc)
        for _ts, digest, _raw, filename in batch:
            _record_intake_media(
                db,
                source_album="inbox_folder",
                external_uuid=digest,
                batch_id=doc.id,
                sha256=digest,
                original_filename=filename,
                result_vault_path=doc.vault_path,
                approval_id=doc.approval_id,
            )
    return created, skipped, notes


def _sync_photos_album(
    db: Database,
    settings: Settings,
) -> tuple[list[DocumentOut], int, list[str]]:
    album_name = settings.photos_documents_album.strip()
    if not album_name:
        return [], 0, []

    try:
        osxphotos = importlib.import_module("osxphotos")
    except ModuleNotFoundError:
        return (
            [],
            0,
            ["Apple Photos sync skipped: optional 'osxphotos' package is not installed."],
        )

    notes: list[str] = []
    created: list[DocumentOut] = []
    skipped = 0
    try:
        photos_db = osxphotos.PhotosDB()
        photos = photos_db.photos(albums=[album_name])
    except Exception as exc:
        return (
            [],
            0,
            [
                f"Apple Photos album '{album_name}' inaccessible "
                f"(check Full Disk Access on macOS): {exc}"
            ],
        )

    pending: list[tuple[float, str, bytes, str]] = []
    with tempfile.TemporaryDirectory(prefix="focus_photos_") as tmp_dir:
        for photo in photos:
            photo_uuid = str(getattr(photo, "uuid", ""))
            if not photo_uuid:
                continue
            if _is_media_processed(db, photo_uuid):
                skipped += 1
                continue
            try:
                exported = photo.export(tmp_dir)
                if not exported:
                    continue
                export_path = Path(exported[0])
                raw = export_path.read_bytes()
                photo_date = getattr(photo, "date", None)
                ts = float(photo_date.timestamp()) if photo_date is not None else 0.0
                pending.append((ts, photo_uuid, raw, export_path.name))
            except Exception as exc:
                notes.append(f"Could not export photo {photo_uuid}: {exc}")

    for batch in _group_by_timestamp_burst(pending, settings.documents_burst_seconds):
        try:
            doc = ingest_document_pages(
                db,
                settings,
                [item[2] for item in batch],
                source="photos_album",
            )
        except InvalidDocumentImageError as exc:
            notes.append(f"Skipped invalid Photos batch ({batch[0][3]}): {exc}")
            skipped += len(batch)
            continue
        created.append(doc)
        for _ts, photo_uuid, raw, filename in batch:
            digest = hashlib.sha256(raw).hexdigest()
            _record_intake_media(
                db,
                source_album=album_name,
                external_uuid=photo_uuid,
                batch_id=doc.id,
                sha256=digest,
                original_filename=filename,
                result_vault_path=doc.vault_path,
                approval_id=doc.approval_id,
            )
    return created, skipped, notes


def sync_document_dropzone(db: Database, settings: Settings) -> DocumentSyncResultOut:
    """Scan watched inbox folder and optional Apple Photos album idempotently."""
    inbox_docs, inbox_skipped, inbox_notes = _sync_inbox_folder(db, settings)
    photos_docs, photos_skipped, photos_notes = _sync_photos_album(db, settings)
    all_docs = [*inbox_docs, *photos_docs]
    return DocumentSyncResultOut(
        processed_count=len(all_docs),
        skipped_count=inbox_skipped + photos_skipped,
        documents=all_docs,
        notes=[*inbox_notes, *photos_notes],
    )
