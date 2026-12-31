"""eBay / Resale Photo Drop-Zone: deterministic photo polisher, AI drafter, and A4 publish."""

from __future__ import annotations

import base64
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
from pathlib import Path
from typing import Any, Literal, cast

import cv2
import httpx
import numpy as np
from PIL import Image, ImageFilter, ImageOps

from focus_os.config import Settings
from focus_os.db import Database
from focus_os.models import (
    ApprovalCreate,
    ApprovalDecisionIn,
    ResaleCondition,
    ResaleFormat,
    ResaleListingOut,
    ResaleListingUpdate,
    ResalePhotoPair,
    ResalePublishRequest,
    ResaleStatus,
    ResaleSyncResultOut,
)
from focus_os.services.approvals import (
    ApprovalAlreadyDecidedError,
    create_approval,
    decide_approval,
    get_approval,
)
from focus_os.services.tasks import today_utc_date, utc_now_iso
from focus_os.services.vault import VaultService

RESALE_CATEGORIES: tuple[str, ...] = (
    "Electronics",
    "Camera & Photo",
    "Audio",
    "Home & Garden",
    "Books & Media",
    "Tools",
    "Sports",
    "Collectibles",
    "General",
)

EBAY_CATEGORY_IDS: dict[str, str] = {
    "Electronics": "293",
    "Camera & Photo": "625",
    "Audio": "14969",
    "Home & Garden": "11700",
    "Books & Media": "267",
    "Tools": "631",
    "Sports": "888",
    "Collectibles": "1",
    "General": "99",
}

CONDITION_TO_EBAY_ENUM: dict[ResaleCondition, str] = {
    "NEW": "NEW",
    "OPEN_BOX": "LIKE_NEW",
    "USED_EXCELLENT": "USED_EXCELLENT",
    "USED_GOOD": "USED_GOOD",
    "USED_ACCEPTABLE": "USED_ACCEPTABLE",
    "FOR_PARTS": "FOR_PARTS_OR_NOT_WORKING",
}

IMAGE_EXTENSIONS: frozenset[str] = frozenset(
    {".jpg", ".jpeg", ".png", ".webp", ".heic", ".tif", ".tiff"}
)
MAX_IMAGE_BYTES = 50 * 1024 * 1024
MAX_LONG_SIDE_PX = 1600
JPEG_QUALITY = 90
EBAY_TITLE_MAX_LEN = 80
FLAW_PRESERVATION_NOTE = "Original item flaws preserved"

_SAFE_SLUG_RE = re.compile(r"[^A-Za-z0-9]+")
_MULTI_SPACE_RE = re.compile(r"\s+")
_SAFE_ID_RE = re.compile(r"^[A-Za-z0-9_-]+$")
_FILENAME_NOISE_RE = re.compile(r"^(?:img|dsc|pxl|photo|image|scan|screenshot)[_-]*\d+$", re.I)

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

_CATEGORY_KEYWORDS: dict[str, tuple[str, ...]] = {
    "Camera & Photo": (
        "camera",
        "kamera",
        "lens",
        "objektiv",
        "dslr",
        "mirrorless",
        "canon",
        "nikon",
        "fujifilm",
        "leica",
        "lumix",
        "tripod",
        "stativ",
        "gopro",
        "eos",
    ),
    "Audio": (
        "headphone",
        "headphones",
        "kopfhörer",
        "kopfhoerer",
        "speaker",
        "lautsprecher",
        "soundbar",
        "microphone",
        "mikrofon",
        "earbuds",
        "airpods",
        "sonos",
        "bose",
        "sennheiser",
        "jbl",
        "marshall",
        "amp",
        "amplifier",
        "turntable",
        "plattenspieler",
        "vinyl",
    ),
    "Electronics": (
        "laptop",
        "macbook",
        "iphone",
        "ipad",
        "tablet",
        "monitor",
        "display",
        "keyboard",
        "tastatur",
        "mouse",
        "maus",
        "router",
        "switch",
        "nintendo",
        "playstation",
        "xbox",
        "kindle",
        "garmin",
        "watch",
        "phone",
        "smartphone",
        "ssd",
        "gpu",
        "adapter",
        "charger",
        "ladegerät",
        "sony",
        "apple",
        "samsung",
        "dell",
        "lenovo",
        "thinkpad",
        "logitech",
        "anker",
    ),
    "Tools": (
        "drill",
        "bohrer",
        "bohrmaschine",
        "bosch",
        "makita",
        "dewalt",
        "milwaukee",
        "saw",
        "säge",
        "saege",
        "wrench",
        "screwdriver",
        "schrauber",
        "multimeter",
        "solder",
        "löt",
        "hammer",
        "level",
        "tool",
        "werkzeug",
    ),
    "Home & Garden": (
        "coffee",
        "kaffee",
        "espresso",
        "kettle",
        "wasserkocher",
        "lamp",
        "lampe",
        "chair",
        "stuhl",
        "table",
        "tisch",
        "vacuum",
        "staubsauger",
        "dyson",
        "miele",
        "philips hue",
        "ikea",
        "kitchen",
        "küche",
        "mixer",
        "toaster",
        "plant",
        "garden",
        "garten",
    ),
    "Books & Media": (
        "book",
        "buch",
        "novel",
        "roman",
        "isbn",
        "hardcover",
        "paperback",
        "blu-ray",
        "bluray",
        "dvd",
        "cd",
        "magazine",
        "comic",
        "manga",
        "textbook",
    ),
    "Sports": (
        "bike",
        "bicycle",
        "fahrrad",
        "helmet",
        "helm",
        "racket",
        "schläger",
        "running",
        "sneaker",
        "shoes",
        "schuhe",
        "ski",
        "snowboard",
        "tent",
        "zelt",
        "backpack",
        "rucksack",
        "dumbbell",
        "hantel",
        "yoga",
        "fitness",
    ),
    "Collectibles": (
        "lego",
        "vintage",
        "retro",
        "rare",
        "selten",
        "limited edition",
        "figure",
        "figur",
        "pokemon",
        "card",
        "coin",
        "münze",
        "stamp",
        "model kit",
        "collectible",
    ),
}

_KNOWN_BRANDS: tuple[str, ...] = (
    "Apple",
    "Sony",
    "Canon",
    "Nikon",
    "Fujifilm",
    "Leica",
    "Bose",
    "Sennheiser",
    "JBL",
    "Sonos",
    "Marshall",
    "Samsung",
    "Lenovo",
    "Dell",
    "Logitech",
    "Anker",
    "Nintendo",
    "PlayStation",
    "Xbox",
    "Garmin",
    "Bosch",
    "Makita",
    "DeWalt",
    "Milwaukee",
    "Dyson",
    "Miele",
    "Philips",
    "IKEA",
    "LEGO",
    "GoPro",
    "Kindle",
    "Keychron",
    "Audio-Technica",
    "Shure",
    "Rode",
    "DJI",
)

_BASE_CATEGORY_PRICE_EUR: dict[str, float] = {
    "Camera & Photo": 185.0,
    "Electronics": 95.0,
    "Audio": 75.0,
    "Tools": 65.0,
    "Home & Garden": 48.0,
    "Sports": 55.0,
    "Collectibles": 45.0,
    "Books & Media": 14.0,
    "General": 35.0,
}

_CONDITION_PRICE_MULTIPLIER: dict[ResaleCondition, float] = {
    "NEW": 1.35,
    "OPEN_BOX": 1.18,
    "USED_EXCELLENT": 1.08,
    "USED_GOOD": 1.0,
    "USED_ACCEPTABLE": 0.78,
    "FOR_PARTS": 0.42,
}

_CONDITION_LABELS: dict[ResaleCondition, str] = {
    "NEW": "New (unused)",
    "OPEN_BOX": "Open box / like new",
    "USED_EXCELLENT": "Used — excellent condition",
    "USED_GOOD": "Used — good condition with normal signs of use",
    "USED_ACCEPTABLE": "Used — acceptable condition with visible wear",
    "FOR_PARTS": "For parts or not working",
}

_DRAFTER_SYSTEM_PROMPT = (
    "You are Focus OS, an honest, practical eBay resale listing assistant. "
    "Identify the item from the hint, filename, optional label OCR, and image if provided. "
    "Return ONLY strict JSON: "
    '{"title": str (<=80 chars), "brand": str, "model_name": str, "category": str, '
    '"condition": str, "listing_format": "AUCTION"|"FIXED_PRICE", '
    '"suggested_price": number, "min_comp_price": number, "max_comp_price": number, '
    '"shipping_tier": str, "description": str}. '
    "Allowed categories: Electronics, Camera & Photo, Audio, Home & Garden, Books & Media, "
    "Tools, Sports, Collectibles, General. "
    "Allowed conditions: NEW, OPEN_BOX, USED_EXCELLENT, USED_GOOD, USED_ACCEPTABLE, FOR_PARTS. "
    "Never invent defects or hide real wear; explicitly mention in description that photos "
    "were lightly light-balanced without altering item wear."
)


class InvalidProductImageError(ValueError):
    """Raised when uploaded bytes are empty, oversized, or cannot be decoded as an image."""


class ResaleListingNotFoundError(LookupError):
    """Raised when a requested resale listing ID does not exist."""


class ResaleStateError(RuntimeError):
    """Raised when an operation conflicts with the listing's current workflow state."""


@dataclass(slots=True)
class ResaleDraft:
    """Structured draft metadata generated before creating a pending resale listing."""

    title: str
    brand: str
    model_name: str
    category: str
    condition: ResaleCondition
    listing_format: ResaleFormat
    description: str
    suggested_price: float
    min_comp_price: float
    max_comp_price: float
    currency: str
    shipping_tier: str
    marketplace: str
    provider_used: str


def _safe_slug(text: str, *, max_len: int = 44, fallback: str = "item") -> str:
    transliterated = text.translate(_UMLAUT_MAP)
    cleaned = _SAFE_SLUG_RE.sub("-", transliterated).strip("-").lower()
    if not cleaned:
        return fallback
    return cleaned[:max_len].strip("-") or fallback


def _atomic_write_bytes(target: Path, data: bytes) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp_path: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            dir=str(target.parent),
            prefix=".focus_ebay_",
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


def _encode_jpeg_bytes(img: Image.Image, quality: int = JPEG_QUALITY) -> bytes:
    buf = io.BytesIO()
    img.convert("RGB").save(buf, format="JPEG", quality=quality, optimize=True)
    return buf.getvalue()


def _marketplace_currency(marketplace: str) -> str:
    code = marketplace.upper()
    if code == "EBAY_US":
        return "USD"
    if code == "EBAY_GB":
        return "GBP"
    return "EUR"


def _default_shipping_tier(category: str, currency: str) -> str:
    if currency == "USD":
        if category == "Books & Media":
            return "USPS Media Mail (4.99 USD)"
        if category in ("Tools", "Home & Garden"):
            return "UPS Ground 10lb (12.99 USD)"
        return "USPS Ground Advantage (7.99 USD)"
    if currency == "GBP":
        if category == "Books & Media":
            return "Royal Mail Tracked 48 Small (3.49 GBP)"
        return "Royal Mail Tracked 48 Medium (5.49 GBP)"
    if category == "Books & Media":
        return "DHL Buechersendung (2.55 EUR)"
    if category in ("Audio", "Camera & Photo"):
        return "DHL Paket 2kg (5.49 EUR)"
    if category in ("Tools", "Home & Garden", "Sports"):
        return "DHL Paket 10kg (10.49 EUR)"
    return "DHL Paket 5kg (6.99 EUR)"


def _normalize_category(raw: str | None) -> str | None:
    if not raw or not raw.strip():
        return None
    low = raw.strip().lower()
    for cat in RESALE_CATEGORIES:
        if cat.lower() == low:
            return cat
    return None


def _normalize_condition(raw: str | None) -> ResaleCondition | None:
    if not raw or not raw.strip():
        return None
    upper = raw.strip().upper()
    if upper in CONDITION_TO_EBAY_ENUM:
        return cast(ResaleCondition, upper)
    return None


def _normalize_format(raw: str | None) -> ResaleFormat | None:
    if not raw or not raw.strip():
        return None
    upper = raw.strip().upper()
    if upper == "AUCTION":
        return "AUCTION"
    if upper == "FIXED_PRICE":
        return "FIXED_PRICE"
    return None


def _ebay_error_excerpt(exc: httpx.HTTPError) -> str:
    if isinstance(exc, httpx.HTTPStatusError):
        status_code = exc.response.status_code
        body = _MULTI_SPACE_RE.sub(" ", exc.response.text).strip()[:280]
        return f"eBay API HTTP {status_code}: {body or exc.response.reason_phrase}"
    return f"eBay API network error: {exc}"


def _build_listing_url(marketplace: str, ebay_listing_id: str, sandbox: bool) -> str:
    domain = "ebay.de" if marketplace.upper() == "EBAY_DE" else (
        "ebay.co.uk" if marketplace.upper() == "EBAY_GB" else "ebay.com"
    )
    prefix = "www.sandbox." if sandbox else "www."
    return f"https://{prefix}{domain}/itm/{ebay_listing_id}"


def _is_safe_listing_id(listing_id: str) -> bool:
    return bool(listing_id) and bool(_SAFE_ID_RE.match(listing_id))


def _listing_dir(settings: Settings, listing_id: str) -> Path:
    if not _is_safe_listing_id(listing_id):
        raise ValueError(f"Invalid listing id: {listing_id!r}")
    root = settings.ebay_output_dir.resolve(strict=False)
    target = (root / listing_id).resolve(strict=False)
    if not target.is_relative_to(root) or target == root:
        raise ValueError("Resolved listing directory escapes ebay_output_dir.")
    return target


def resolve_resale_photo_path(
    settings: Settings,
    listing_id: str,
    kind: Literal["before", "after"],
    index: int,
) -> Path | None:
    """Resolve a before/after photo path strictly inside settings.ebay_output_dir."""
    if kind not in ("before", "after") or index < 0 or index > 999:
        return None
    if not _is_safe_listing_id(listing_id):
        return None
    output_root = settings.ebay_output_dir.resolve(strict=False)
    candidate = (output_root / listing_id / f"{kind}_{index}.jpg").resolve(strict=False)
    if not candidate.is_relative_to(output_root) or not candidate.is_file():
        return None
    return candidate


def _cap_long_side(img: Image.Image, max_side: int = MAX_LONG_SIDE_PX) -> Image.Image:
    width, height = img.size
    longest = max(width, height)
    if longest <= max_side:
        return img.copy()
    scale = max_side / float(longest)
    new_w = max(1, int(round(width * scale)))
    new_h = max(1, int(round(height * scale)))
    return img.resize((new_w, new_h), Image.Resampling.LANCZOS)


def polish_product_photo(image_bytes: bytes) -> tuple[Image.Image, Image.Image, list[str]]:
    """Deterministically light-balance and sharpen a resale photo without altering item flaws.

    NEVER uses generative AI, inpainting, or retouching. Preserves real scratches, scuffs,
    serial numbers, and surface wear so listings remain honest.
    """
    if not image_bytes:
        raise InvalidProductImageError("Uploaded image is empty.")
    if len(image_bytes) > MAX_IMAGE_BYTES:
        raise InvalidProductImageError("Uploaded image exceeds 50 MB limit.")

    try:
        with Image.open(io.BytesIO(image_bytes)) as opened:
            opened.load()
            transposed = ImageOps.exif_transpose(opened)
            rgb_img = (transposed if transposed is not None else opened).convert("RGB")
    except (OSError, ValueError, Image.DecompressionBombError) as exc:
        raise InvalidProductImageError(f"Invalid image data: {exc}") from exc

    before_img = _cap_long_side(rgb_img, MAX_LONG_SIDE_PX)
    adjustments: list[str] = []
    if rgb_img.size != before_img.size:
        adjustments.append(
            f"Resized longest side to {max(before_img.size)}px "
            f"({before_img.width}x{before_img.height})"
        )

    arr_rgb = np.asarray(before_img, dtype=np.float32)

    # 1. Conservative Gray-World white balance (clamped 0.85..1.18 to preserve true colors).
    ch_means = arr_rgb.reshape(-1, 3).mean(axis=0)
    gray_mean = float(ch_means.mean())
    if gray_mean > 1.0 and float(ch_means.min()) > 1.0:
        gains = np.clip(gray_mean / ch_means, 0.85, 1.18)
        if float(np.max(np.abs(gains - 1.0))) >= 0.01:
            arr_rgb = np.clip(arr_rgb * gains.reshape(1, 1, 3), 0.0, 255.0)
            adjustments.append(
                "Gray-world white balance "
                f"(gains R={gains[0]:.2f}, G={gains[1]:.2f}, B={gains[2]:.2f}; clamped 0.85..1.18)"
            )

    # 2. Gentle gamma exposure lift if mean luminance is dark (< 115).
    lum = 0.299 * arr_rgb[:, :, 0] + 0.587 * arr_rgb[:, :, 1] + 0.114 * arr_rgb[:, :, 2]
    mean_lum = float(lum.mean())
    if 1.0 < mean_lum < 115.0:
        target_lum = 128.0
        raw_gamma = float(np.log(target_lum / 255.0) / np.log(mean_lum / 255.0))
        gamma = float(np.clip(raw_gamma, 0.62, 0.96))
        norm = np.clip(arr_rgb / 255.0, 0.0, 1.0)
        arr_rgb = np.clip(np.power(norm, gamma) * 255.0, 0.0, 255.0)
        adjustments.append(
            f"Gentle gamma exposure lift (luminance {mean_lum:.0f} -> gamma={gamma:.2f})"
        )

    # 3. Subtle LAB-space CLAHE micro-contrast (clipLimit=1.4, tileGridSize=(8,8)).
    u8_rgb = np.clip(arr_rgb, 0.0, 255.0).astype(np.uint8)
    bgr = cv2.cvtColor(u8_rgb, cv2.COLOR_RGB2BGR)
    lab = cv2.cvtColor(bgr, cv2.COLOR_BGR2LAB)
    l_chan, a_chan, b_chan = cv2.split(lab)
    clahe = cv2.createCLAHE(clipLimit=1.4, tileGridSize=(8, 8))
    l_clahe = clahe.apply(l_chan)
    merged = cv2.merge((l_clahe, a_chan, b_chan))
    rgb_clahe = cv2.cvtColor(merged, cv2.COLOR_LAB2RGB)
    adjustments.append("Subtle LAB CLAHE micro-contrast (clipLimit=1.4, grid=8x8)")

    # 4. Mild unsharp mask so product labels and surface textures stay crisp.
    after_img = Image.fromarray(rgb_clahe, mode="RGB").filter(
        ImageFilter.UnsharpMask(radius=1.2, percent=85, threshold=3)
    )
    adjustments.append("Mild unsharp mask (radius=1.2, percent=85, threshold=3)")

    # 5. Honesty guarantee always recorded.
    adjustments.append(FLAW_PRESERVATION_NOTE)
    return before_img, after_img, adjustments


def _extract_label_ocr_snippet(image: Image.Image) -> str:
    """Optionally read short text snippets from product labels on photo 0 via Tesseract."""
    binary = shutil.which("tesseract")
    if binary is None:
        return ""
    try:
        with tempfile.TemporaryDirectory(prefix="focus_ebay_ocr_") as tmp_dir:
            img_path = Path(tmp_dir) / "label.png"
            image.save(img_path, format="PNG")
            proc = subprocess.run(
                [binary, str(img_path), "stdout", "--psm", "6"],
                capture_output=True,
                text=True,
                timeout=10,
                check=False,
            )
            if proc.returncode != 0:
                return ""
            cleaned = _MULTI_SPACE_RE.sub(" ", proc.stdout).strip()
            return cleaned[:600]
    except (OSError, subprocess.SubprocessError):
        return ""


def _clean_filename_hint(filename: str) -> str:
    stem = Path(filename).stem.strip()
    if not stem or _FILENAME_NOISE_RE.match(stem):
        return ""
    cleaned = _SAFE_SLUG_RE.sub(" ", stem.replace("_", " ").replace("-", " "))
    cleaned = _MULTI_SPACE_RE.sub(" ", cleaned).strip()
    return cleaned if len(cleaned) >= 3 else ""


def _detect_brand(haystack: str) -> str:
    low = haystack.lower()
    for brand in _KNOWN_BRANDS:
        if re.search(rf"\b{re.escape(brand.lower())}\b", low):
            return brand
    return ""


def _detect_category(haystack: str) -> str:
    low = haystack.lower()
    best_cat = "General"
    best_score = 0
    for cat, keywords in _CATEGORY_KEYWORDS.items():
        score = sum(1 for kw in keywords if kw in low)
        if score > best_score:
            best_score = score
            best_cat = cat
    return best_cat


def _detect_model_name(hint: str, brand: str) -> str:
    text = _MULTI_SPACE_RE.sub(" ", hint).strip()
    if not text:
        return ""
    if brand:
        stripped = re.sub(rf"\b{re.escape(brand)}\b", "", text, flags=re.IGNORECASE).strip()
        stripped = _MULTI_SPACE_RE.sub(" ", stripped).strip(" -:,")
        return stripped[:60]
    return ""


def _round_price(value: float) -> float:
    return float(max(1.0, round(value, 2)))


def _draft_heuristic(
    *,
    item_hint: str,
    filenames: list[str],
    ocr_snippet: str,
    condition: ResaleCondition,
    listing_format: ResaleFormat,
    suggested_price_override: float | None,
    marketplace: str,
) -> ResaleDraft:
    currency = _marketplace_currency(marketplace)
    cleaned_hint = _MULTI_SPACE_RE.sub(" ", item_hint.strip())
    file_hints = [h for f in filenames if (h := _clean_filename_hint(f))]
    primary_source = cleaned_hint or (file_hints[0] if file_hints else "")

    haystack = " ".join(part for part in [cleaned_hint, *file_hints, ocr_snippet] if part).strip()
    brand = _detect_brand(haystack)
    category = _detect_category(haystack)
    model_name = _detect_model_name(primary_source, brand)

    if primary_source:
        title_base = primary_source
    elif brand and ocr_snippet:
        title_base = f"{brand} {ocr_snippet[:50]}"
    elif brand:
        title_base = f"{brand} {category} Item"
    elif ocr_snippet:
        title_base = ocr_snippet[:65]
    else:
        title_base = f"{category} Resale Item"

    title_base = _MULTI_SPACE_RE.sub(" ", title_base).strip(" -:,|")
    if brand and brand.lower() not in title_base.lower():
        title_base = f"{brand} {title_base}"
    if len(title_base) > EBAY_TITLE_MAX_LEN:
        title_base = title_base[:EBAY_TITLE_MAX_LEN].rsplit(" ", 1)[0].strip() or title_base[
            :EBAY_TITLE_MAX_LEN
        ]

    base_price = _BASE_CATEGORY_PRICE_EUR.get(category, 35.0)
    cond_mult = _CONDITION_PRICE_MULTIPLIER.get(condition, 1.0)
    if currency == "USD":
        currency_mult = 1.08
    elif currency == "GBP":
        currency_mult = 0.86
    else:
        currency_mult = 1.0

    if suggested_price_override is not None and suggested_price_override >= 0:
        suggested = round(float(suggested_price_override), 2)
    else:
        suggested = float(max(5, round(base_price * cond_mult * currency_mult)))

    anchor = suggested if suggested > 0 else float(max(5, round(base_price * cond_mult)))
    min_comp = _round_price(anchor * 0.78)
    max_comp = _round_price(anchor * 1.22)
    shipping_tier = _default_shipping_tier(category, currency)
    cond_label = _CONDITION_LABELS[condition]

    details_lines = [
        f"## {title_base}",
        "",
        f"- **Brand:** {brand or 'See photos / unbranded'}",
    ]
    if model_name:
        details_lines.append(f"- **Model / Variant:** {model_name}")
    details_lines.extend(
        [
            f"- **Category:** {category}",
            f"- **Condition:** {cond_label}",
            f"- **Estimated Market Range:** {min_comp:.2f}–{max_comp:.2f} {currency}",
            f"- **Shipping:** {shipping_tier}",
            "",
            "### Photo & Honesty Note",
            "Photos show the exact item you will receive. They have been deterministically "
            "light-balanced and mildly sharpened for clarity without generative AI editing, "
            "so any real wear, scuffs, or scratches remain visible and unaltered.",
        ]
    )
    if ocr_snippet:
        details_lines.extend(
            [
                "",
                "### Label Text Snapshot (OCR)",
                ocr_snippet[:240],
            ]
        )

    return ResaleDraft(
        title=title_base[:EBAY_TITLE_MAX_LEN],
        brand=brand,
        model_name=model_name,
        category=category,
        condition=condition,
        listing_format=listing_format,
        description="\n".join(details_lines),
        suggested_price=suggested,
        min_comp_price=min_comp,
        max_comp_price=max_comp,
        currency=currency,
        shipping_tier=shipping_tier,
        marketplace=marketplace.upper(),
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


def _thumbnail_jpeg_b64(img: Image.Image, max_side: int = 768) -> str:
    thumb = _cap_long_side(img, max_side)
    return base64.b64encode(_encode_jpeg_bytes(thumb, quality=80)).decode("ascii")


def _call_anthropic_proxy_draft(
    prompt: str,
    image_b64: str | None,
    settings: Settings,
) -> dict[str, Any]:
    if not settings.llm_proxy_url:
        raise ValueError("No llm_proxy_url configured.")
    content: list[dict[str, Any]] = []
    if image_b64:
        content.append(
            {
                "type": "image",
                "source": {"type": "base64", "media_type": "image/jpeg", "data": image_b64},
            }
        )
    content.append({"type": "text", "text": prompt})
    resp = httpx.post(
        settings.llm_proxy_url,
        json={
            "model": settings.llm_model,
            "max_tokens": 700,
            "system": _DRAFTER_SYSTEM_PROMPT,
            "messages": [{"role": "user", "content": content}],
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


def _call_gemini_draft(
    prompt: str,
    image_b64: str | None,
    settings: Settings,
) -> dict[str, Any]:
    if not settings.gemini_api_key:
        raise ValueError("No gemini_api_key configured.")
    parts: list[dict[str, Any]] = []
    if image_b64:
        parts.append({"inlineData": {"mimeType": "image/jpeg", "data": image_b64}})
    parts.append({"text": prompt})
    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{settings.gemini_model}:generateContent"
    )
    resp = httpx.post(
        url,
        params={"key": settings.gemini_api_key},
        json={
            "systemInstruction": {"parts": [{"text": _DRAFTER_SYSTEM_PROMPT}]},
            "contents": [{"parts": parts}],
            "generationConfig": {"responseMimeType": "application/json"},
        },
        timeout=min(settings.llm_timeout_seconds, 10.0),
    )
    resp.raise_for_status()
    payload = resp.json()
    text = str(payload["candidates"][0]["content"]["parts"][0]["text"])
    return _extract_json_object(text)


def _validate_llm_draft(
    data: dict[str, Any],
    *,
    fallback: ResaleDraft,
    condition_override: ResaleCondition,
    format_override: ResaleFormat,
    suggested_price_override: float | None,
    provider_name: str,
) -> ResaleDraft:
    raw_title = _MULTI_SPACE_RE.sub(" ", str(data.get("title") or "")).strip()
    title = raw_title[:EBAY_TITLE_MAX_LEN] or fallback.title
    category = _normalize_category(str(data.get("category") or "")) or fallback.category

    def _safe_float(val: Any, default: float) -> float:
        try:
            parsed = float(val)
        except (TypeError, ValueError):
            return default
        return round(parsed, 2) if parsed >= 0 else default

    suggested = (
        round(float(suggested_price_override), 2)
        if suggested_price_override is not None and suggested_price_override >= 0
        else _safe_float(data.get("suggested_price"), fallback.suggested_price)
    )
    min_comp = _safe_float(data.get("min_comp_price"), fallback.min_comp_price)
    max_comp = _safe_float(data.get("max_comp_price"), fallback.max_comp_price)
    if max_comp < min_comp:
        min_comp, max_comp = max_comp, min_comp

    description = str(data.get("description") or "").strip() or fallback.description
    if "light-balanced" not in description.lower() and "wear" not in description.lower():
        description += (
            "\n\nPhotos are lightly light-balanced for clarity without altering item wear."
        )

    return ResaleDraft(
        title=title,
        brand=str(data.get("brand") or "").strip()[:80] or fallback.brand,
        model_name=str(data.get("model_name") or "").strip()[:80] or fallback.model_name,
        category=category,
        condition=condition_override,
        listing_format=format_override,
        description=description,
        suggested_price=suggested,
        min_comp_price=min_comp,
        max_comp_price=max_comp,
        currency=fallback.currency,
        shipping_tier=str(data.get("shipping_tier") or "").strip()[:80] or fallback.shipping_tier,
        marketplace=fallback.marketplace,
        provider_used=provider_name,
    )


def draft_resale_listing(
    *,
    settings: Settings,
    item_hint: str = "",
    filenames: list[str] | None = None,
    ocr_snippet: str = "",
    preview_image: Image.Image | None = None,
    condition: ResaleCondition = "USED_GOOD",
    listing_format: ResaleFormat = "AUCTION",
    suggested_price: float | None = None,
    marketplace: str | None = None,
) -> ResaleDraft:
    """Draft an honest eBay resale listing using configured Vision/Text LLM or offline fallback."""
    resolved_marketplace = (marketplace or settings.ebay_marketplace or "EBAY_DE").strip().upper()
    file_list = filenames or []
    fallback = _draft_heuristic(
        item_hint=item_hint,
        filenames=file_list,
        ocr_snippet=ocr_snippet,
        condition=condition,
        listing_format=listing_format,
        suggested_price_override=suggested_price,
        marketplace=resolved_marketplace,
    )

    provider = settings.llm_provider
    if provider != "heuristic":
        prompt = (
            f"Marketplace: {resolved_marketplace} (currency: {fallback.currency})\n"
            f"Item hint: {item_hint or '(none)'}\n"
            f"Filenames: {', '.join(file_list) if file_list else '(none)'}\n"
            f"Condition override: {condition}\n"
            f"Listing format override: {listing_format}\n"
            f"Label OCR snippet: {ocr_snippet[:500] or '(none)'}\n"
        )
        image_b64 = _thumbnail_jpeg_b64(preview_image) if preview_image is not None else None
        attempts: list[tuple[str, Any]] = []
        if provider == "anthropic_proxy":
            attempts = [("anthropic_proxy", _call_anthropic_proxy_draft)]
        elif provider == "gemini":
            attempts = [("gemini", _call_gemini_draft)]
        elif provider == "auto":
            attempts = [
                ("anthropic_proxy", _call_anthropic_proxy_draft),
                ("gemini", _call_gemini_draft),
            ]
        for name, fn in attempts:
            try:
                raw = fn(prompt, image_b64, settings)
                return _validate_llm_draft(
                    raw,
                    fallback=fallback,
                    condition_override=condition,
                    format_override=listing_format,
                    suggested_price_override=suggested_price,
                    provider_name=name,
                )
            except (httpx.HTTPError, KeyError, IndexError, ValueError, TypeError):
                continue

    return fallback


def _write_vault_note(
    db: Database,
    settings: Settings,
    *,
    listing_id: str,
    draft: ResaleDraft,
    approval_id: str,
    photo_count: int,
    source: str,
) -> str | None:
    try:
        vault = VaultService(db, settings)
        slug = _safe_slug(draft.title, max_len=44, fallback="listing")
        rel_path = f"Focus/eBay/{today_utc_date()}_{slug}.md"
        cat_tag = _safe_slug(draft.category, max_len=24, fallback="general")
        markdown = (
            "---\n"
            "type: resale_listing\n"
            f"listing_id: {listing_id}\n"
            f"approval_id: {approval_id}\n"
            f"title: {json.dumps(draft.title, ensure_ascii=False)}\n"
            f"brand: {json.dumps(draft.brand, ensure_ascii=False)}\n"
            f"category: {draft.category}\n"
            f"condition: {draft.condition}\n"
            f"listing_format: {draft.listing_format}\n"
            f"suggested_price: {draft.suggested_price:.2f}\n"
            f"currency: {draft.currency}\n"
            f"marketplace: {draft.marketplace}\n"
            "status: pending_approval\n"
            f"source: {source}\n"
            f"tags: [ebay, resale, {cat_tag}]\n"
            "---\n\n"
            f"# {draft.title}\n\n"
            "## Pricing & Logistics\n\n"
            f"- **Suggested Price:** {draft.suggested_price:.2f} {draft.currency}\n"
            f"- **Comp Range:** {draft.min_comp_price:.2f}–{draft.max_comp_price:.2f} "
            f"{draft.currency}\n"
            f"- **Format:** `{draft.listing_format}`\n"
            f"- **Condition:** `{draft.condition}`\n"
            f"- **Shipping:** {draft.shipping_tier}\n"
            f"- **Photos:** {photo_count} before/after pair(s) (flaws preserved)\n"
            f"- **A4 Approval Gate:** `{approval_id}`\n\n"
            "## Draft Description\n\n"
            f"{draft.description}\n"
        )
        note = vault.append_note(rel_path, markdown)
        return note.rel_path
    except (OSError, ValueError):
        return None


def _approval_payload_from_row(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "listing_id": str(row["id"]),
        "title": str(row["title"]),
        "suggested_price": float(row["suggested_price"]),
        "currency": str(row["currency"]),
        "condition": str(row["condition"]),
        "listing_format": str(row["listing_format"]),
        "marketplace": str(row["marketplace"]),
        "shipping_tier": str(row["shipping_tier"]),
    }


def _row_to_listing(row: sqlite3.Row) -> ResaleListingOut:
    raw_pairs = json.loads(str(row["photo_pairs_json"] or "[]"))
    photos = [ResalePhotoPair.model_validate(item) for item in raw_pairs if isinstance(item, dict)]
    return ResaleListingOut(
        id=str(row["id"]),
        title=str(row["title"]),
        brand=str(row["brand"]),
        model_name=str(row["model_name"]),
        category=str(row["category"]),
        condition=cast(ResaleCondition, str(row["condition"])),
        listing_format=cast(ResaleFormat, str(row["listing_format"])),
        description=str(row["description"]),
        suggested_price=float(row["suggested_price"]),
        min_comp_price=(
            float(row["min_comp_price"]) if row["min_comp_price"] is not None else None
        ),
        max_comp_price=(
            float(row["max_comp_price"]) if row["max_comp_price"] is not None else None
        ),
        currency=str(row["currency"]),
        shipping_tier=str(row["shipping_tier"]),
        marketplace=str(row["marketplace"]),
        status=cast(ResaleStatus, str(row["status"])),
        photos=photos,
        vault_path=str(row["vault_path"]) if row["vault_path"] is not None else None,
        approval_id=str(row["approval_id"]) if row["approval_id"] is not None else None,
        ebay_sku=str(row["ebay_sku"]) if row["ebay_sku"] is not None else None,
        ebay_offer_id=str(row["ebay_offer_id"]) if row["ebay_offer_id"] is not None else None,
        ebay_listing_id=(
            str(row["ebay_listing_id"]) if row["ebay_listing_id"] is not None else None
        ),
        ebay_listing_url=(
            str(row["ebay_listing_url"]) if row["ebay_listing_url"] is not None else None
        ),
        publish_error=str(row["publish_error"] or ""),
        source=str(row["source"]),
        created_at=str(row["created_at"]),
        updated_at=str(row["updated_at"]),
    )


def ingest_resale_photos(
    db: Database,
    settings: Settings,
    photos_bytes: list[bytes],
    *,
    filenames: list[str] | None = None,
    item_hint: str = "",
    condition: ResaleCondition = "USED_GOOD",
    listing_format: ResaleFormat = "AUCTION",
    suggested_price: float | None = None,
    marketplace: str | None = None,
    source: str = "upload",
) -> ResaleListingOut:
    """Polish product photos deterministically, draft listing, write Vault note, and queue A4.

    NEVER publishes to eBay. Always creates the listing with status='pending_approval'.
    """
    if not photos_bytes:
        raise InvalidProductImageError("At least one product photo is required.")

    polished: list[tuple[Image.Image, Image.Image, list[str]]] = [
        polish_product_photo(raw) for raw in photos_bytes
    ]
    listing_id = f"lst_{uuid.uuid4().hex[:12]}"
    out_dir = _listing_dir(settings, listing_id)
    out_dir.mkdir(parents=True, exist_ok=True)

    photo_pairs: list[ResalePhotoPair] = []
    after_path_0: Path | None = None
    try:
        for idx, (before_img, after_img, adjustments) in enumerate(polished):
            before_path = out_dir / f"before_{idx}.jpg"
            after_path = out_dir / f"after_{idx}.jpg"
            _atomic_write_bytes(before_path, _encode_jpeg_bytes(before_img))
            _atomic_write_bytes(after_path, _encode_jpeg_bytes(after_img))
            if idx == 0:
                after_path_0 = after_path
            photo_pairs.append(
                ResalePhotoPair(
                    index=idx,
                    before_url=f"/api/v1/ebay/listings/{listing_id}/photos/before/{idx}",
                    after_url=f"/api/v1/ebay/listings/{listing_id}/photos/after/{idx}",
                    width=after_img.width,
                    height=after_img.height,
                    adjustments=adjustments,
                )
            )
    except Exception:
        with contextlib.suppress(OSError):
            shutil.rmtree(out_dir, ignore_errors=True)
        raise

    ocr_snippet = _extract_label_ocr_snippet(polished[0][1])
    draft = draft_resale_listing(
        settings=settings,
        item_hint=item_hint,
        filenames=filenames,
        ocr_snippet=ocr_snippet,
        preview_image=polished[0][1],
        condition=condition,
        listing_format=listing_format,
        suggested_price=suggested_price,
        marketplace=marketplace,
    )

    approval = create_approval(
        db,
        ApprovalCreate(
            kind="ebay_listing",
            title=f"Publish eBay listing: {draft.title}"[:240],
            summary=(
                f"{draft.category} · {draft.condition} · "
                f"{draft.suggested_price:.2f} {draft.currency} ({draft.listing_format})"
            ),
            payload={
                "listing_id": listing_id,
                "title": draft.title,
                "suggested_price": draft.suggested_price,
                "currency": draft.currency,
                "condition": draft.condition,
                "listing_format": draft.listing_format,
                "marketplace": draft.marketplace,
                "shipping_tier": draft.shipping_tier,
            },
            preview_paths=[str(after_path_0)] if after_path_0 is not None else [],
        ),
    )

    vault_path = _write_vault_note(
        db,
        settings,
        listing_id=listing_id,
        draft=draft,
        approval_id=approval.id,
        photo_count=len(photo_pairs),
        source=source,
    )

    now = utc_now_iso()
    with db.connect() as conn:
        conn.execute(
            """
            INSERT INTO resale_listings (
                id, title, brand, model_name, category, condition, listing_format,
                description, suggested_price, min_comp_price, max_comp_price, currency,
                shipping_tier, marketplace, status, photo_pairs_json, vault_path,
                approval_id, ebay_sku, ebay_offer_id, ebay_listing_id, ebay_listing_url,
                publish_error, source, created_at, updated_at
            ) VALUES (
                ?, ?, ?, ?, ?, ?, ?,
                ?, ?, ?, ?, ?,
                ?, ?, 'pending_approval', ?, ?,
                ?, NULL, NULL, NULL, NULL,
                '', ?, ?, ?
            )
            """,
            (
                listing_id,
                draft.title,
                draft.brand,
                draft.model_name,
                draft.category,
                draft.condition,
                draft.listing_format,
                draft.description,
                draft.suggested_price,
                draft.min_comp_price,
                draft.max_comp_price,
                draft.currency,
                draft.shipping_tier,
                draft.marketplace,
                json.dumps([p.model_dump() for p in photo_pairs]),
                vault_path,
                approval.id,
                source,
                now,
                now,
            ),
        )
        row = conn.execute("SELECT * FROM resale_listings WHERE id = ?", (listing_id,)).fetchone()
    return _row_to_listing(row)


def list_resale_listings(
    db: Database,
    *,
    status: str | None = None,
    limit: int = 30,
) -> list[ResaleListingOut]:
    """List resale listings ordered newest first with optional status filter."""
    capped = max(1, min(limit, 200))
    clauses: list[str] = []
    params: list[object] = []
    if status and status.strip():
        clauses.append("status = ?")
        params.append(status.strip())
    query = "SELECT * FROM resale_listings"
    if clauses:
        query += " WHERE " + " AND ".join(clauses)
    query += " ORDER BY created_at DESC, rowid DESC LIMIT ?"
    params.append(capped)
    with db.connect() as conn:
        rows = conn.execute(query, params).fetchall()
    return [_row_to_listing(row) for row in rows]


def get_resale_listing(db: Database, listing_id: str) -> ResaleListingOut | None:
    """Fetch a single resale listing by ID, or None if missing."""
    with db.connect() as conn:
        row = conn.execute("SELECT * FROM resale_listings WHERE id = ?", (listing_id,)).fetchone()
    return _row_to_listing(row) if row is not None else None


def update_resale_listing(
    db: Database,
    listing_id: str,
    patch: ResaleListingUpdate,
) -> ResaleListingOut:
    """Update editable listing fields while pending/draft and keep approval payload in sync."""
    changes = patch.model_dump(exclude_unset=True)
    now = utc_now_iso()
    with db.connect() as conn:
        row = conn.execute("SELECT * FROM resale_listings WHERE id = ?", (listing_id,)).fetchone()
        if row is None:
            raise ResaleListingNotFoundError(f"Resale listing '{listing_id}' not found")
        current_status = str(row["status"])
        if current_status in ("published", "rejected"):
            raise ResaleStateError(
                f"Cannot edit listing '{listing_id}' in status '{current_status}'"
            )

        allowed_cols = (
            "title",
            "brand",
            "model_name",
            "category",
            "condition",
            "listing_format",
            "description",
            "suggested_price",
            "shipping_tier",
        )
        set_clauses: list[str] = []
        params: list[object] = []
        for col in allowed_cols:
            if col in changes and changes[col] is not None:
                value = changes[col]
                if isinstance(value, str):
                    value = value.strip()
                if col == "title":
                    value = str(value)[:EBAY_TITLE_MAX_LEN]
                set_clauses.append(f"{col} = ?")
                params.append(value)

        if set_clauses:
            set_clauses.append("updated_at = ?")
            params.append(now)
            params.append(listing_id)
            conn.execute(
                f"UPDATE resale_listings SET {', '.join(set_clauses)} WHERE id = ?",
                params,
            )

        updated = conn.execute(
            "SELECT * FROM resale_listings WHERE id = ?", (listing_id,)
        ).fetchone()
        approval_id = str(updated["approval_id"]) if updated["approval_id"] is not None else None
        if approval_id:
            payload = _approval_payload_from_row(updated)
            conn.execute(
                """
                UPDATE approval_items
                SET title = ?, payload_json = ?
                WHERE id = ?
                """,
                (
                    f"Publish eBay listing: {updated['title']}"[:240],
                    json.dumps(payload),
                    approval_id,
                ),
            )
    return _row_to_listing(updated)


def _build_ebay_payloads(
    listing: ResaleListingOut,
    settings: Settings,
) -> tuple[str, str, dict[str, Any], dict[str, Any]]:
    base_url = "https://api.sandbox.ebay.com" if settings.ebay_sandbox else "https://api.ebay.com"
    sku = f"FOCUS-{listing.id[:12].upper()}"
    ebay_condition = CONDITION_TO_EBAY_ENUM.get(listing.condition, "USED_GOOD")
    aspects: dict[str, list[str]] = {}
    if listing.brand:
        aspects["Brand"] = [listing.brand]
    if listing.model_name:
        aspects["Model"] = [listing.model_name]

    inventory_item: dict[str, Any] = {
        "availability": {"shipToLocationAvailability": {"quantity": 1}},
        "condition": ebay_condition,
        "product": {
            "title": listing.title[:EBAY_TITLE_MAX_LEN],
            "description": listing.description,
            **({"aspects": aspects} if aspects else {}),
        },
    }

    offer_payload: dict[str, Any] = {
        "sku": sku,
        "marketplaceId": listing.marketplace,
        "format": listing.listing_format,
        "availableQuantity": 1,
        "categoryId": EBAY_CATEGORY_IDS.get(listing.category, "99"),
        "listingDescription": listing.description,
        "merchantLocationKey": settings.ebay_merchant_location_key or "default",
        "pricingSummary": {
            "price": {
                "value": f"{listing.suggested_price:.2f}",
                "currency": listing.currency,
            }
        },
    }
    policies: dict[str, str] = {}
    if settings.ebay_fulfillment_policy_id:
        policies["fulfillmentPolicyId"] = settings.ebay_fulfillment_policy_id
    if settings.ebay_payment_policy_id:
        policies["paymentPolicyId"] = settings.ebay_payment_policy_id
    if settings.ebay_return_policy_id:
        policies["returnPolicyId"] = settings.ebay_return_policy_id
    if policies:
        offer_payload["listingPolicies"] = policies

    return base_url, sku, inventory_item, offer_payload


def _mark_approval_executed(
    db: Database,
    approval_id: str | None,
    *,
    sku: str,
    ebay_offer_id: str,
    ebay_listing_id: str,
    ebay_listing_url: str,
) -> None:
    if not approval_id:
        return
    now = utc_now_iso()
    with db.connect() as conn:
        row = conn.execute(
            "SELECT audit_log_json FROM approval_items WHERE id = ?",
            (approval_id,),
        ).fetchone()
        if row is None:
            return
        audit_log: list[dict[str, Any]] = json.loads(str(row["audit_log_json"] or "[]"))
        audit_log.append(
            {
                "at": now,
                "action": "executed",
                "ebay_sku": sku,
                "ebay_offer_id": ebay_offer_id,
                "ebay_listing_id": ebay_listing_id,
                "ebay_listing_url": ebay_listing_url,
            }
        )
        conn.execute(
            """
            UPDATE approval_items
            SET status = 'executed',
                audit_log_json = ?,
                executed_at = ?
            WHERE id = ?
            """,
            (json.dumps(audit_log), now, approval_id),
        )


def _execute_ebay_sell_api(
    listing: ResaleListingOut,
    settings: Settings,
    mode: Literal["publish", "draft_only"],
) -> dict[str, Any]:
    """Save ready-to-submit eBay payload locally, or execute the 3-step Sell/Inventory API."""
    base_url, sku, inventory_item, offer_payload = _build_ebay_payloads(listing, settings)
    out_dir = _listing_dir(settings, listing.id)
    out_dir.mkdir(parents=True, exist_ok=True)
    payload_file = out_dir / "ebay_payload.json"

    bundle = {
        "sku": sku,
        "marketplace": listing.marketplace,
        "base_url": base_url,
        "inventory_item": inventory_item,
        "offer": offer_payload,
    }
    _atomic_write_bytes(payload_file, json.dumps(bundle, indent=2).encode("utf-8"))

    token = (settings.ebay_access_token or "").strip()
    if mode == "draft_only" or not token:
        publish_error = (
            "eBay draft saved locally. Set FOCUS_EBAY_ACCESS_TOKEN in .env "
            "to publish live via eBay Sell API."
            if (mode == "publish" and not token)
            else ""
        )
        return {
            "status": "draft_saved",
            "ebay_sku": sku,
            "ebay_offer_id": listing.ebay_offer_id,
            "ebay_listing_id": listing.ebay_listing_id,
            "ebay_listing_url": listing.ebay_listing_url,
            "publish_error": publish_error,
        }

    content_language = "de-DE" if listing.marketplace.upper() == "EBAY_DE" else "en-US"
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
        "Content-Language": content_language,
        "Accept": "application/json",
    }
    offer_id: str | None = listing.ebay_offer_id
    try:
        with httpx.Client(timeout=15.0) as client:
            inv_resp = client.put(
                f"{base_url}/sell/inventory/v1/inventory_item/{sku}",
                headers=headers,
                json=inventory_item,
            )
            inv_resp.raise_for_status()

            offer_resp = client.post(
                f"{base_url}/sell/inventory/v1/offer",
                headers=headers,
                json=offer_payload,
            )
            offer_resp.raise_for_status()
            offer_data = offer_resp.json()
            offer_id = str(offer_data["offerId"])

            pub_resp = client.post(
                f"{base_url}/sell/inventory/v1/offer/{offer_id}/publish",
                headers=headers,
            )
            pub_resp.raise_for_status()
            pub_data = pub_resp.json()
            ebay_listing_id = str(pub_data["listingId"])
    except httpx.HTTPError as exc:
        return {
            "status": "publish_failed",
            "ebay_sku": sku,
            "ebay_offer_id": offer_id,
            "ebay_listing_id": None,
            "ebay_listing_url": None,
            "publish_error": _ebay_error_excerpt(exc),
        }
    except (KeyError, ValueError, TypeError) as exc:
        return {
            "status": "publish_failed",
            "ebay_sku": sku,
            "ebay_offer_id": offer_id,
            "ebay_listing_id": None,
            "ebay_listing_url": None,
            "publish_error": f"Unexpected eBay API response: {exc}",
        }

    listing_url = _build_listing_url(listing.marketplace, ebay_listing_id, settings.ebay_sandbox)
    return {
        "status": "published",
        "ebay_sku": sku,
        "ebay_offer_id": offer_id,
        "ebay_listing_id": ebay_listing_id,
        "ebay_listing_url": listing_url,
        "publish_error": "",
    }


def approve_and_publish_listing(
    db: Database,
    settings: Settings,
    listing_id: str,
    req: ResalePublishRequest,
) -> ResaleListingOut:
    """Enforce A4 approval, save draft payload locally, or publish via eBay Sell/Inventory API."""
    listing = get_resale_listing(db, listing_id)
    if listing is None:
        raise ResaleListingNotFoundError(f"Resale listing '{listing_id}' not found")
    if listing.status in ("published", "rejected"):
        raise ResaleStateError(
            f"Listing '{listing_id}' is already '{listing.status}' and cannot be published"
        )

    if req.edits is not None:
        listing = update_resale_listing(db, listing_id, req.edits)

    if listing.approval_id:
        appr = get_approval(db, listing.approval_id)
        if appr is not None:
            if appr.status == "rejected":
                raise ResaleStateError(
                    f"Linked A4 approval '{listing.approval_id}' was rejected"
                )
            if appr.status == "pending":
                with contextlib.suppress(ApprovalAlreadyDecidedError):
                    decide_approval(
                        db,
                        listing.approval_id,
                        ApprovalDecisionIn(decision="approved", notes=req.notes),
                    )

    outcome = _execute_ebay_sell_api(listing, settings, req.mode)
    now = utc_now_iso()
    with db.connect() as conn:
        conn.execute(
            """
            UPDATE resale_listings
            SET status = ?,
                ebay_sku = ?,
                ebay_offer_id = ?,
                ebay_listing_id = ?,
                ebay_listing_url = ?,
                publish_error = ?,
                updated_at = ?
            WHERE id = ?
            """,
            (
                outcome["status"],
                outcome["ebay_sku"],
                outcome["ebay_offer_id"],
                outcome["ebay_listing_id"],
                outcome["ebay_listing_url"],
                outcome["publish_error"],
                now,
                listing_id,
            ),
        )
        updated_row = conn.execute(
            "SELECT * FROM resale_listings WHERE id = ?", (listing_id,)
        ).fetchone()

    updated = _row_to_listing(updated_row)
    if outcome["status"] == "published":
        _mark_approval_executed(
            db,
            updated.approval_id,
            sku=str(outcome["ebay_sku"]),
            ebay_offer_id=str(outcome["ebay_offer_id"]),
            ebay_listing_id=str(outcome["ebay_listing_id"]),
            ebay_listing_url=str(outcome["ebay_listing_url"]),
        )
        if updated.vault_path:
            with contextlib.suppress(OSError, ValueError):
                VaultService(db, settings).append_note(
                    updated.vault_path,
                    (
                        f"- **Published:** {now}\n"
                        f"- **SKU:** `{outcome['ebay_sku']}`\n"
                        f"- **Listing ID:** `{outcome['ebay_listing_id']}`\n"
                        f"- **URL:** {outcome['ebay_listing_url']}\n"
                    ),
                    heading="Published Listing",
                )
    return updated


def reject_resale_listing(
    db: Database,
    listing_id: str,
    notes: str = "",
) -> ResaleListingOut:
    """Reject a pending/draft listing and mirror the decision to its linked A4 approval."""
    listing = get_resale_listing(db, listing_id)
    if listing is None:
        raise ResaleListingNotFoundError(f"Resale listing '{listing_id}' not found")
    if listing.status == "published":
        raise ResaleStateError(f"Cannot reject listing '{listing_id}' because it is published")

    if listing.approval_id:
        appr = get_approval(db, listing.approval_id)
        if appr is not None and appr.status == "pending":
            with contextlib.suppress(ApprovalAlreadyDecidedError):
                decide_approval(
                    db,
                    listing.approval_id,
                    ApprovalDecisionIn(decision="rejected", notes=notes),
                )

    now = utc_now_iso()
    with db.connect() as conn:
        conn.execute(
            """
            UPDATE resale_listings
            SET status = 'rejected', updated_at = ?
            WHERE id = ?
            """,
            (now, listing_id),
        )
        row = conn.execute("SELECT * FROM resale_listings WHERE id = ?", (listing_id,)).fetchone()
    return _row_to_listing(row)


def delete_resale_listing(db: Database, settings: Settings, listing_id: str) -> bool:
    """Delete a resale listing record and remove its jailed photo/payload folder."""
    with db.connect() as conn:
        row = conn.execute(
            "SELECT id FROM resale_listings WHERE id = ?", (listing_id,)
        ).fetchone()
        if row is None:
            return False
        conn.execute("DELETE FROM resale_listings WHERE id = ?", (listing_id,))

    with contextlib.suppress(ValueError, OSError):
        target_dir = _listing_dir(settings, listing_id)
        if target_dir.is_dir():
            shutil.rmtree(target_dir, ignore_errors=True)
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


def _sync_ebay_inbox_folder(
    db: Database,
    settings: Settings,
) -> tuple[list[ResaleListingOut], int, list[str]]:
    inbox_dir = settings.ebay_inbox_dir
    if not inbox_dir.exists() or not inbox_dir.is_dir():
        return [], 0, [f"eBay inbox folder does not exist yet: {inbox_dir}"]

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
    created: list[ResaleListingOut] = []
    for batch in _group_by_timestamp_burst(pending, settings.ebay_burst_seconds):
        try:
            listing = ingest_resale_photos(
                db,
                settings,
                [item[2] for item in batch],
                filenames=[item[3] for item in batch],
                source="inbox_ebay_folder",
            )
        except InvalidProductImageError as exc:
            notes.append(f"Skipped invalid eBay inbox batch ({batch[0][3]}): {exc}")
            skipped += len(batch)
            continue
        created.append(listing)
        for _ts, digest, _raw, filename in batch:
            _record_intake_media(
                db,
                source_album="inbox_ebay_folder",
                external_uuid=digest,
                batch_id=listing.id,
                sha256=digest,
                original_filename=filename,
                result_vault_path=listing.vault_path,
                approval_id=listing.approval_id,
            )
    return created, skipped, notes


def _sync_ebay_photos_album(
    db: Database,
    settings: Settings,
) -> tuple[list[ResaleListingOut], int, list[str]]:
    album_name = settings.photos_ebay_album.strip()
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
    created: list[ResaleListingOut] = []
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
    with tempfile.TemporaryDirectory(prefix="focus_ebay_photos_") as tmp_dir:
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

    for batch in _group_by_timestamp_burst(pending, settings.ebay_burst_seconds):
        try:
            listing = ingest_resale_photos(
                db,
                settings,
                [item[2] for item in batch],
                filenames=[item[3] for item in batch],
                source="photos_ebay_album",
            )
        except InvalidProductImageError as exc:
            notes.append(f"Skipped invalid Photos batch ({batch[0][3]}): {exc}")
            skipped += len(batch)
            continue
        created.append(listing)
        for _ts, photo_uuid, raw, filename in batch:
            digest = hashlib.sha256(raw).hexdigest()
            _record_intake_media(
                db,
                source_album=album_name,
                external_uuid=photo_uuid,
                batch_id=listing.id,
                sha256=digest,
                original_filename=filename,
                result_vault_path=listing.vault_path,
                approval_id=listing.approval_id,
            )
    return created, skipped, notes


def sync_ebay_dropzone(db: Database, settings: Settings) -> ResaleSyncResultOut:
    """Scan watched eBay inbox folder and optional Apple Photos album idempotently."""
    inbox_listings, inbox_skipped, inbox_notes = _sync_ebay_inbox_folder(db, settings)
    photos_listings, photos_skipped, photos_notes = _sync_ebay_photos_album(db, settings)
    all_listings = [*inbox_listings, *photos_listings]
    return ResaleSyncResultOut(
        processed_count=len(all_listings),
        skipped_count=inbox_skipped + photos_skipped,
        listings=all_listings,
        notes=[*inbox_notes, *photos_notes],
    )
