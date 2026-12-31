"""Tests for Phase 3 Documents Photo Drop-Zone service, REST router, and FastMCP tools."""

from __future__ import annotations

import io
import json
import os
import shutil
import time
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw, ImageFont
from pypdf import PdfReader

from focus_os.config import Settings
from focus_os.db import Database
from focus_os.mcp_server.server import create_mcp_server
from focus_os.services.documents import (
    InvalidDocumentImageError,
    build_searchable_pdf,
    classify_document,
    enhance_document_page,
)


def _load_font(size: int = 38) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = (
        "/System/Library/Fonts/Supplemental/Arial.ttf",
        "/System/Library/Fonts/Helvetica.ttc",
        "/Library/Fonts/Arial.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    )
    for path in candidates:
        if Path(path).is_file():
            try:
                return ImageFont.truetype(path, size=size)
            except OSError:
                continue
    return ImageFont.load_default(size=size)


def _make_letter_image_bytes(
    lines: list[str],
    *,
    width: int = 1200,
    height: int = 1600,
    shadow_gradient: bool = False,
    fmt: str = "PNG",
) -> bytes:
    """Render readable synthetic letter pages with optional uneven room shadow."""
    img = Image.new("RGB", (width, height), color=(252, 252, 250))
    draw = ImageDraw.Draw(img)
    font = _load_font(42)

    y = 140
    for line in lines:
        draw.text((110, y), line, fill=(20, 20, 24), font=font)
        y += 86

    if shadow_gradient:
        arr = np.asarray(img, dtype=np.float32)
        xs = np.linspace(0.52, 1.0, width, dtype=np.float32)[None, :, None]
        ys = np.linspace(0.75, 1.0, height, dtype=np.float32)[:, None, None]
        shaded = np.clip(arr * xs * ys, 0, 255).astype(np.uint8)
        img = Image.fromarray(shaded, mode="RGB")

    buf = io.BytesIO()
    img.save(buf, format=fmt)
    return buf.getvalue()


def _make_blank_image_bytes(*, width: int = 800, height: int = 1000) -> bytes:
    img = Image.new("RGB", (width, height), color=(248, 248, 248))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def test_enhance_document_page_crisp_bw_and_color_and_validation() -> None:
    shadowed = _make_letter_image_bytes(
        [
            "ALLIANZ INSURANCE",
            "Invoice #4421",
            "Please pay by 2027-01-20",
        ],
        shadow_gradient=True,
    )
    bw_img = enhance_document_page(shadowed, bw_mode=True)
    assert bw_img.mode == "L"
    arr = np.asarray(bw_img, dtype=np.uint8)
    # Shadowed left margin should be lifted to crisp white paper, ink stays dark.
    assert float(np.percentile(arr[:, :80], 90)) >= 235.0
    assert int(arr.min()) <= 60

    color_img = enhance_document_page(shadowed, bw_mode=False)
    assert color_img.mode == "RGB"

    with pytest.raises(InvalidDocumentImageError):
        enhance_document_page(b"")
    with pytest.raises(InvalidDocumentImageError):
        enhance_document_page(b"not-an-image-at-all")


def test_classify_document_german_and_english_heuristics(test_settings: Settings) -> None:
    de_res = classify_document(
        "Finanzamt Musterstadt\nSteuerbescheid 2026\nDatum: 10.01.2027\nFrist: 15.02.2027\n"
        "Bitte zahlen Sie den Betrag fristgerecht.",
        "",
        None,
        test_settings,
    )
    assert de_res.category == "Tax"
    assert de_res.deadline == "2027-02-15"
    assert de_res.doc_date == "2027-01-10"
    assert de_res.confidence >= 0.85

    blank_res = classify_document("", "", None, test_settings)
    assert blank_res.confidence == 0.65
    assert "no urgent action" in blank_res.action_required.lower()


def test_build_searchable_pdf_pillow_fallback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("focus_os.services.documents._detect_tesseract", lambda: (None, ""))
    p1 = Image.new("L", (600, 800), color=255)
    p2 = Image.new("L", (600, 800), color=245)
    out = tmp_path / "fallback.pdf"
    text, engine = build_searchable_pdf([p1, p2], out)
    assert engine == "pillow-only"
    assert text == ""
    assert out.is_file()
    reader = PdfReader(str(out))
    assert len(reader.pages) == 2


def test_ingest_multipage_letter_reorders_ocr_files_vault_task_and_serves(
    client: TestClient, test_settings: Settings, tmp_vault: Path
) -> None:
    page1 = _make_letter_image_bytes(
        [
            "ALLIANZ INSURANCE",
            "Invoice #4421",
            "Date: 2027-01-05",
            "Please pay by 2027-01-20",
            "Page 1 of 2",
        ],
        shadow_gradient=True,
    )
    page2 = _make_letter_image_bytes(
        [
            "ALLIANZ INSURANCE",
            "Payment reference: ALZ-4421-99",
            "Keep this page for your records.",
            "Page 2 of 2",
        ]
    )

    # Intentionally upload page 2 BEFORE page 1 to verify marker-based reordering.
    resp = client.post(
        "/api/v1/documents/ingest",
        files=[
            ("files", ("p2.png", page2, "image/png")),
            ("files", ("p1.png", page1, "image/png")),
        ],
        data={"title_hint": "", "bw_mode": "true"},
    )
    assert resp.status_code == 201, resp.text
    doc = resp.json()
    doc_id = doc["id"]
    assert doc["page_count"] == 2
    assert doc["pdf_url"] == f"/api/v1/documents/{doc_id}/pdf"
    assert doc["preview_url"] == f"/api/v1/documents/{doc_id}/preview"

    pdf_path = Path(doc["pdf_path"])
    assert pdf_path.is_file()
    assert pdf_path.is_relative_to(test_settings.documents_output_dir)

    reader = PdfReader(str(pdf_path))
    assert len(reader.pages) == 2

    if shutil.which("tesseract") is not None:
        assert doc["ocr_engine"] == "tesseract"
        assert "ALLIANZ" in doc["ocr_excerpt"].upper()
        assert doc["category"] == "Insurance"
        assert doc["deadline"] == "2027-01-20"
        assert doc["task_id"] is not None
        assert doc["approval_id"] is None
        assert pdf_path.parent.name == "Insurance"
        assert pdf_path.parent.parent.name == "2027"
        # First PDF page should now be Page 1 of 2 after natural reordering.
        first_page_text = (reader.pages[0].extract_text() or "").lower()
        assert "page 1" in first_page_text or "invoice" in first_page_text

    # Companion Vault note created & indexed.
    assert doc["vault_path"] is not None
    vault_file = tmp_vault / doc["vault_path"]
    assert vault_file.is_file()
    assert "document_id:" in vault_file.read_text(encoding="utf-8")

    # Serving PDF and preview.
    pdf_resp = client.get(f"/api/v1/documents/{doc_id}/pdf")
    assert pdf_resp.status_code == 200
    assert pdf_resp.headers["content-type"] == "application/pdf"
    assert pdf_resp.content.startswith(b"%PDF")

    prev_resp = client.get(f"/api/v1/documents/{doc_id}/preview")
    assert prev_resp.status_code == 200
    assert prev_resp.headers["content-type"] == "image/png"
    with Image.open(io.BytesIO(prev_resp.content)) as preview_img:
        assert preview_img.width <= 640

    # List filter + get single.
    listing = client.get("/api/v1/documents", params={"category": doc["category"]})
    assert listing.status_code == 200
    assert any(item["id"] == doc_id for item in listing.json())

    single = client.get(f"/api/v1/documents/{doc_id}")
    assert single.status_code == 200
    assert single.json()["id"] == doc_id

    # Ingesting the exact same content again never overwrites the existing PDF.
    resp2 = client.post(
        "/api/v1/documents/ingest",
        files=[("files", ("p1.png", page1, "image/png"))],
        data={"title_hint": doc["title"], "category_override": doc["category"]},
    )
    assert resp2.status_code == 201
    pdf_path_2 = Path(resp2.json()["pdf_path"])
    assert pdf_path_2 != pdf_path
    assert pdf_path.is_file()
    assert pdf_path_2.is_file()

    # Delete removes DB row and jailed artifacts.
    del_resp = client.delete(f"/api/v1/documents/{doc_id}")
    assert del_resp.status_code == 200
    assert del_resp.json() == {"deleted": True, "id": doc_id}
    assert not pdf_path.exists()
    assert client.get(f"/api/v1/documents/{doc_id}").status_code == 404
    assert client.delete(f"/api/v1/documents/{doc_id}").status_code == 404


def test_ingest_rejects_invalid_and_empty_uploads(client: TestClient) -> None:
    bad_resp = client.post(
        "/api/v1/documents/ingest",
        files=[("files", ("bad.png", b"definitely not an image", "image/png"))],
    )
    assert bad_resp.status_code == 400

    empty_resp = client.post(
        "/api/v1/documents/ingest",
        files=[("files", ("empty.png", b"", "image/png"))],
    )
    assert empty_resp.status_code == 400


def test_low_confidence_blank_page_creates_a4_approval_card(client: TestClient) -> None:
    blank = _make_blank_image_bytes()
    resp = client.post(
        "/api/v1/documents/ingest",
        files=[("files", ("blank.png", blank, "image/png"))],
    )
    assert resp.status_code == 201
    doc = resp.json()
    assert doc["confidence"] < 0.80
    assert doc["approval_id"] is not None

    appr_resp = client.get("/api/v1/approvals", params={"kind": "document_filing"})
    assert appr_resp.status_code == 200
    approvals = appr_resp.json()
    match = next(item for item in approvals if item["id"] == doc["approval_id"])
    assert match["status"] == "pending"
    assert match["payload"]["document_id"] == doc["id"]
    assert len(match["preview_paths"]) == 1
    assert Path(match["preview_paths"][0]).is_file()


def test_pdf_endpoint_enforces_path_jail(
    client: TestClient, db: Database, tmp_path: Path
) -> None:
    outside = tmp_path / "secret.pdf"
    outside.write_bytes(b"%PDF-1.4\n%secret\n")

    resp = client.post(
        "/api/v1/documents/ingest",
        files=[("files", ("blank.png", _make_blank_image_bytes(), "image/png"))],
    )
    assert resp.status_code == 201
    doc_id = resp.json()["id"]

    with db.connect() as conn:
        conn.execute("UPDATE documents SET pdf_path = ? WHERE id = ?", (str(outside), doc_id))

    assert client.get(f"/api/v1/documents/{doc_id}/pdf").status_code == 404


def test_sync_inbox_burst_grouping_and_deduplication(
    client: TestClient, test_settings: Settings
) -> None:
    inbox = test_settings.documents_inbox_dir
    inbox.mkdir(parents=True, exist_ok=True)

    now = time.time()
    p1 = inbox / "shot_01.png"
    p2 = inbox / "shot_02.png"
    p3 = inbox / "shot_03_later.png"

    p1.write_bytes(_make_letter_image_bytes(["ALLIANZ INSURANCE", "Page 1 of 2"]))
    p2.write_bytes(_make_letter_image_bytes(["ALLIANZ INSURANCE", "Page 2 of 2"]))
    p3.write_bytes(_make_letter_image_bytes(["STADTWERKE BERLIN", "Electricity statement"]))

    # Burst 1: p1 and p2 within 10s (< documents_burst_seconds=120).
    os.utime(p1, (now - 600, now - 600))
    os.utime(p2, (now - 590, now - 590))
    # Burst 2: p3 10 minutes later.
    os.utime(p3, (now, now))

    run1 = client.post("/api/v1/documents/sync-inbox")
    assert run1.status_code == 200, run1.text
    body1 = run1.json()
    assert body1["processed_count"] == 2
    assert body1["skipped_count"] == 0
    page_counts = sorted(doc["page_count"] for doc in body1["documents"])
    assert page_counts == [1, 2]
    assert any("osxphotos" in note.lower() for note in body1["notes"])

    # Second run must skip all 3 files idempotently via SHA-256 in intake_media.
    run2 = client.post("/api/v1/documents/sync-inbox")
    assert run2.status_code == 200
    body2 = run2.json()
    assert body2["processed_count"] == 0
    assert body2["skipped_count"] == 3


@pytest.mark.asyncio
async def test_documents_mcp_tools_and_resource(
    db: Database, test_settings: Settings, tmp_path: Path
) -> None:
    mcp = create_mcp_server(db, test_settings)

    img_path = tmp_path / "mcp_letter.png"
    img_path.write_bytes(
        _make_letter_image_bytes(
            [
                "CITY UTILITIES",
                "Monthly Water Bill",
                "Please pay by 2027-02-01",
            ]
        )
    )

    ingested = await mcp.call_tool(
        "ingest_document_files",
        {
            "file_paths": [str(img_path)],
            "title_hint": "Water Bill",
            "category_override": "Utilities",
            "bw_mode": True,
        },
    )
    assert ingested.structured_content is not None
    doc = ingested.structured_content
    doc_id = doc["id"]
    assert doc["source"] == "mcp"
    assert doc["category"] == "Utilities"

    listed = await mcp.call_tool("list_documents", {"category": "Utilities", "limit": 10})
    assert listed.structured_content is not None
    items = listed.structured_content["result"]
    assert any(item["id"] == doc_id for item in items)

    fetched = await mcp.call_tool("get_document", {"document_id": doc_id})
    assert fetched.structured_content is not None
    assert fetched.structured_content["id"] == doc_id

    # Put a file into inbox and sync via MCP tool.
    inbox = test_settings.documents_inbox_dir
    inbox.mkdir(parents=True, exist_ok=True)
    (inbox / "mcp_drop.png").write_bytes(_make_blank_image_bytes())
    synced = await mcp.call_tool("sync_document_dropzone", {})
    assert synced.structured_content is not None
    assert synced.structured_content["processed_count"] == 1

    resource_res = await mcp.read_resource("focus://documents/recent")
    contents = resource_res.contents
    assert len(contents) >= 1
    recent_data = json.loads(str(contents[0].content))
    assert len(recent_data) == 2
    assert any(item["id"] == doc_id for item in recent_data)
