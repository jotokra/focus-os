"""Tests for Phase 4 eBay / Resale Photo Drop-Zone service, REST router, and FastMCP tools."""

from __future__ import annotations

import io
import json
import os
import time
from pathlib import Path
from typing import Any

import httpx
import numpy as np
import pytest
from fastapi.testclient import TestClient
from fastmcp.exceptions import ToolError
from PIL import Image, ImageDraw

from focus_os.app import create_app
from focus_os.config import Settings
from focus_os.db import Database
from focus_os.mcp_server.server import create_mcp_server
from focus_os.services.ebay import (
    FLAW_PRESERVATION_NOTE,
    InvalidProductImageError,
    draft_resale_listing,
    polish_product_photo,
)


def _make_product_photo_bytes(
    *,
    width: int = 900,
    height: int = 700,
    bg_rgb: tuple[int, int, int] = (72, 62, 50),
    with_scratch: bool = True,
    exif_orientation: int | None = None,
    fmt: str = "JPEG",
) -> bytes:
    """Create a realistic dim warm-tinted synthetic product photo with a visible scratch."""
    img = Image.new("RGB", (width, height), color=bg_rgb)
    draw = ImageDraw.Draw(img)
    # Product body rectangle.
    draw.rectangle(
        (width // 4, height // 4, (3 * width) // 4, (3 * height) // 4),
        fill=(95, 92, 90),
    )
    # Subtle product label patch.
    draw.rectangle(
        (width // 3, height // 2, (2 * width) // 3, (5 * height) // 8),
        fill=(195, 190, 180),
    )
    if with_scratch:
        # Honest dark scuff/scratch line that must remain intact after polishing.
        draw.line(
            (width // 2 - 40, height // 3, width // 2 + 50, height // 3 + 35),
            fill=(15, 12, 12),
            width=4,
        )

    exif_bytes: bytes | None = None
    if exif_orientation is not None:
        exif = img.getexif()
        exif[0x0112] = exif_orientation
        exif_bytes = exif.tobytes()

    buf = io.BytesIO()
    if exif_bytes is not None:
        img.save(buf, format=fmt, exif=exif_bytes)
    else:
        img.save(buf, format=fmt)
    return buf.getvalue()


def test_polish_product_photo_deterministic_and_preserves_flaws() -> None:
    # Oversized dim warm-tinted photo rotated via EXIF tag 6 (90° CW -> portrait after transpose).
    raw = _make_product_photo_bytes(
        width=2000,
        height=1200,
        bg_rgb=(68, 56, 44),
        with_scratch=True,
        exif_orientation=6,
        fmt="JPEG",
    )
    before_img, after_img, adjustments = polish_product_photo(raw)

    # EXIF transposed + longest side capped to 1600px.
    assert max(before_img.size) == 1600
    assert before_img.height == 1600
    assert before_img.width == 960
    assert after_img.size == before_img.size
    assert before_img.mode == "RGB"
    assert after_img.mode == "RGB"

    # Exposure should be gently lifted relative to the dark original.
    before_mean = float(np.asarray(before_img, dtype=np.float32).mean())
    after_mean = float(np.asarray(after_img, dtype=np.float32).mean())
    assert before_mean < 115.0
    assert after_mean > before_mean

    # Honesty guarantee and key deterministic steps must be recorded.
    joined = " | ".join(adjustments).lower()
    assert "gray-world white balance" in joined
    assert "gamma exposure lift" in joined
    assert "clahe" in joined
    assert "unsharp mask" in joined
    assert FLAW_PRESERVATION_NOTE in adjustments

    # Dark scratch/scuff contrast stays visible (not erased/inpainted).
    after_arr = np.asarray(after_img, dtype=np.uint8)
    assert int(after_arr.min()) < 65

    with pytest.raises(InvalidProductImageError):
        polish_product_photo(b"")
    with pytest.raises(InvalidProductImageError):
        polish_product_photo(b"not-an-image")


def test_ingest_creates_pending_a4_vault_note_and_serves_before_after(
    client: TestClient, test_settings: Settings, tmp_vault: Path
) -> None:
    photo = _make_product_photo_bytes()
    resp = client.post(
        "/api/v1/ebay/ingest",
        files=[("files", ("sony_wh1000xm4_headphones.jpg", photo, "image/jpeg"))],
        data={
            "item_hint": "Sony WH-1000XM4 Wireless Headphones",
            "condition": "USED_EXCELLENT",
            "listing_format": "FIXED_PRICE",
            "suggested_price": "179.99",
            "marketplace": "EBAY_DE",
        },
    )
    assert resp.status_code == 201, resp.text
    listing = resp.json()
    listing_id = listing["id"]

    # Mandatory A4 gate: never auto-publishes.
    assert listing["status"] == "pending_approval"
    assert listing["ebay_listing_id"] is None
    assert listing["brand"] == "Sony"
    assert listing["category"] == "Audio"
    assert listing["condition"] == "USED_EXCELLENT"
    assert listing["listing_format"] == "FIXED_PRICE"
    assert listing["suggested_price"] == 179.99
    assert listing["min_comp_price"] < listing["suggested_price"] < listing["max_comp_price"]
    assert listing["currency"] == "EUR"
    assert len(listing["title"]) <= 80
    assert "light-balanced" in listing["description"].lower()
    assert len(listing["photos"]) == 1
    assert FLAW_PRESERVATION_NOTE in listing["photos"][0]["adjustments"]

    # Both before/after JPEGs saved and served cleanly.
    out_dir = test_settings.ebay_output_dir / listing_id
    assert (out_dir / "before_0.jpg").is_file()
    assert (out_dir / "after_0.jpg").is_file()

    before_resp = client.get(listing["photos"][0]["before_url"])
    after_resp = client.get(listing["photos"][0]["after_url"])
    assert before_resp.status_code == 200
    assert before_resp.headers["content-type"] == "image/jpeg"
    assert before_resp.content[:2] == b"\xff\xd8"
    assert after_resp.status_code == 200
    assert after_resp.headers["content-type"] == "image/jpeg"
    assert after_resp.content[:2] == b"\xff\xd8"

    # Out-of-range index & traversal attempts return 404.
    assert client.get(f"/api/v1/ebay/listings/{listing_id}/photos/after/99").status_code == 404
    assert client.get("/api/v1/ebay/listings/..%2Fsecret/photos/after/0").status_code == 404

    # Linked A4 approval card exists and is pending.
    assert listing["approval_id"] is not None
    appr_resp = client.get("/api/v1/approvals", params={"kind": "ebay_listing"})
    assert appr_resp.status_code == 200
    appr = next(item for item in appr_resp.json() if item["id"] == listing["approval_id"])
    assert appr["status"] == "pending"
    assert appr["payload"]["listing_id"] == listing_id
    assert appr["payload"]["suggested_price"] == 179.99
    assert appr["preview_paths"] == [str(out_dir / "after_0.jpg")]

    # Vault note created under Focus/eBay/YYYY-MM-DD_<slug>.md.
    assert listing["vault_path"] is not None
    assert listing["vault_path"].startswith("Focus/eBay/")
    vault_file = tmp_vault / listing["vault_path"]
    assert vault_file.is_file()
    assert f"listing_id: {listing_id}" in vault_file.read_text(encoding="utf-8")

    # Editing fields updates listing and keeps approval payload in sync.
    patch_resp = client.patch(
        f"/api/v1/ebay/listings/{listing_id}",
        json={
            "title": "Sony WH-1000XM4 Black Headphones Case",
            "suggested_price": 165.0,
            "shipping_tier": "DHL Paket 2kg (5.49 EUR)",
        },
    )
    assert patch_resp.status_code == 200
    patched = patch_resp.json()
    assert patched["title"] == "Sony WH-1000XM4 Black Headphones Case"
    assert patched["suggested_price"] == 165.0
    assert patched["shipping_tier"] == "DHL Paket 2kg (5.49 EUR)"

    appr_after_resp = client.get("/api/v1/approvals", params={"kind": "ebay_listing"})
    appr_after = next(
        item for item in appr_after_resp.json() if item["id"] == listing["approval_id"]
    )
    assert appr_after["payload"]["title"] == "Sony WH-1000XM4 Black Headphones Case"
    assert appr_after["payload"]["suggested_price"] == 165.0
    assert appr_after["payload"]["shipping_tier"] == "DHL Paket 2kg (5.49 EUR)"

    # Delete cleans up DB and jailed folder.
    del_resp = client.delete(f"/api/v1/ebay/listings/{listing_id}")
    assert del_resp.status_code == 200
    assert del_resp.json() == {"deleted": True, "id": listing_id}
    assert not out_dir.exists()
    assert client.get(f"/api/v1/ebay/listings/{listing_id}").status_code == 404


def test_ingest_rejects_empty_and_invalid_uploads(client: TestClient) -> None:
    empty_resp = client.post(
        "/api/v1/ebay/ingest",
        files=[("files", ("empty.jpg", b"", "image/jpeg"))],
    )
    assert empty_resp.status_code == 400

    bad_resp = client.post(
        "/api/v1/ebay/ingest",
        files=[("files", ("bad.jpg", b"not-an-image", "image/jpeg"))],
    )
    assert bad_resp.status_code == 400


def test_draft_only_and_missing_token_safe_save(
    client: TestClient, test_settings: Settings
) -> None:
    photo = _make_product_photo_bytes()
    ingest = client.post(
        "/api/v1/ebay/ingest",
        files=[("files", ("drill.jpg", photo, "image/jpeg"))],
        data={"item_hint": "Bosch Cordless Drill"},
    )
    assert ingest.status_code == 201
    listing_id = ingest.json()["id"]

    # Mode=draft_only writes ebay_payload.json locally and clears publish_error.
    draft_resp = client.post(
        f"/api/v1/ebay/listings/{listing_id}/approve-publish",
        json={"mode": "draft_only", "notes": "Saving draft first"},
    )
    assert draft_resp.status_code == 200
    draft = draft_resp.json()
    assert draft["status"] == "draft_saved"
    assert draft["ebay_sku"] == f"FOCUS-{listing_id[:12].upper()}"
    assert draft["publish_error"] == ""

    payload_file = test_settings.ebay_output_dir / listing_id / "ebay_payload.json"
    assert payload_file.is_file()
    saved_bundle = json.loads(payload_file.read_text(encoding="utf-8"))
    assert saved_bundle["sku"] == draft["ebay_sku"]
    assert saved_bundle["inventory_item"]["product"]["title"] == draft["title"]

    # Mode=publish without FOCUS_EBAY_ACCESS_TOKEN still returns 200 and saves draft cleanly.
    missing_tok_resp = client.post(
        f"/api/v1/ebay/listings/{listing_id}/approve-publish",
        json={"mode": "publish", "notes": "Try live without token"},
    )
    assert missing_tok_resp.status_code == 200
    safe = missing_tok_resp.json()
    assert safe["status"] == "draft_saved"
    assert "FOCUS_EBAY_ACCESS_TOKEN" in safe["publish_error"]


def test_mocked_ebay_sell_api_three_step_publish_and_double_publish_409(
    tmp_path: Path, tmp_vault: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cfg = Settings(
        db_path=tmp_path / "ebay_pub.db",
        vault_path=tmp_vault,
        static_dir=tmp_path / "no_static",
        llm_provider="heuristic",
        scheduler_enabled=False,
        ebay_output_dir=tmp_path / "ebay_out",
        ebay_inbox_dir=tmp_path / "ebay_inbox",
        ebay_sandbox=True,
        ebay_marketplace="EBAY_DE",
        ebay_access_token="secret-test-oauth-token",
        ebay_fulfillment_policy_id="FULFILL-1",
        ebay_payment_policy_id="PAY-1",
        ebay_return_policy_id="RET-1",
    )
    app = create_app(cfg)
    calls: list[tuple[str, str, dict[str, Any] | None]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers.get("Authorization") == "Bearer secret-test-oauth-token"
        assert request.headers.get("Content-Language") == "de-DE"
        body = json.loads(request.content.decode("utf-8")) if request.content else None
        calls.append((request.method, str(request.url), body))
        if request.method == "PUT" and "/sell/inventory/v1/inventory_item/" in request.url.path:
            return httpx.Response(204)
        if request.method == "POST" and request.url.path == "/sell/inventory/v1/offer":
            return httpx.Response(201, json={"offerId": "OFFER-9988"})
        if (
            request.method == "POST"
            and request.url.path == "/sell/inventory/v1/offer/OFFER-9988/publish"
        ):
            return httpx.Response(200, json={"listingId": "123456789012"})
        return httpx.Response(404, json={"error": "unexpected"})

    transport = httpx.MockTransport(handler)
    real_client_cls = httpx.Client

    def _patched_client(*args: Any, **kwargs: Any) -> httpx.Client:
        # Only intercept outbound eBay calls; leave TestClient's ASGI transport untouched.
        if "transport" not in kwargs:
            kwargs["transport"] = transport
        return real_client_cls(*args, **kwargs)

    monkeypatch.setattr("focus_os.services.ebay.httpx.Client", _patched_client)

    with TestClient(app) as c:
        ingest = c.post(
            "/api/v1/ebay/ingest",
            files=[("files", ("canon_eos.jpg", _make_product_photo_bytes(), "image/jpeg"))],
            data={"item_hint": "Canon EOS R6 Camera Body", "suggested_price": "1250"},
        )
        assert ingest.status_code == 201
        listing = ingest.json()
        listing_id = listing["id"]
        sku = f"FOCUS-{listing_id[:12].upper()}"

        pub = c.post(
            f"/api/v1/ebay/listings/{listing_id}/approve-publish",
            json={
                "mode": "publish",
                "notes": "Verified serial & condition",
                "edits": {"suggested_price": 1290.0},
            },
        )
        assert pub.status_code == 200, pub.text
        published = pub.json()
        assert published["status"] == "published"
        assert published["suggested_price"] == 1290.0
        assert published["ebay_sku"] == sku
        assert published["ebay_offer_id"] == "OFFER-9988"
        assert published["ebay_listing_id"] == "123456789012"
        assert published["ebay_listing_url"] == "https://www.sandbox.ebay.de/itm/123456789012"
        assert published["publish_error"] == ""

        # Verify exact 3-step call sequence.
        assert len(calls) == 3
        assert calls[0][0] == "PUT"
        assert calls[0][1] == f"https://api.sandbox.ebay.com/sell/inventory/v1/inventory_item/{sku}"
        assert calls[1][0] == "POST"
        assert calls[1][1] == "https://api.sandbox.ebay.com/sell/inventory/v1/offer"
        assert calls[1][2] is not None
        assert calls[1][2]["listingPolicies"]["fulfillmentPolicyId"] == "FULFILL-1"
        assert calls[1][2]["pricingSummary"]["price"]["value"] == "1290.00"
        assert calls[2][0] == "POST"
        assert calls[2][1] == "https://api.sandbox.ebay.com/sell/inventory/v1/offer/OFFER-9988/publish"

        # Linked approval card is marked executed with timestamp.
        appr_resp = c.get("/api/v1/approvals", params={"kind": "ebay_listing"})
        appr = next(item for item in appr_resp.json() if item["id"] == listing["approval_id"])
        assert appr["status"] == "executed"
        assert appr["executed_at"] is not None
        assert any(entry["action"] == "executed" for entry in appr["audit_log"])

        # Vault note includes live URL.
        vault_text = (tmp_vault / published["vault_path"]).read_text(encoding="utf-8")
        assert "https://www.sandbox.ebay.de/itm/123456789012" in vault_text

        # Double-publish and post-publish edit are both rejected with 409.
        dup = c.post(
            f"/api/v1/ebay/listings/{listing_id}/approve-publish",
            json={"mode": "publish"},
        )
        assert dup.status_code == 409
        edit_after = c.patch(
            f"/api/v1/ebay/listings/{listing_id}",
            json={"title": "Should Fail"},
        )
        assert edit_after.status_code == 409


def test_ebay_sell_api_http_error_marks_publish_failed(
    tmp_path: Path, tmp_vault: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cfg = Settings(
        db_path=tmp_path / "ebay_fail.db",
        vault_path=tmp_vault,
        static_dir=tmp_path / "no_static",
        llm_provider="heuristic",
        scheduler_enabled=False,
        ebay_output_dir=tmp_path / "ebay_out",
        ebay_inbox_dir=tmp_path / "ebay_inbox",
        ebay_sandbox=False,
        ebay_access_token="top-secret-token",
    )
    app = create_app(cfg)

    def fail_handler(request: httpx.Request) -> httpx.Response:
        assert request.url.host == "api.ebay.com"
        return httpx.Response(503, text="Service temporarily unavailable")

    real_client_cls = httpx.Client

    def _patched_client(*args: Any, **kwargs: Any) -> httpx.Client:
        if "transport" not in kwargs:
            kwargs["transport"] = httpx.MockTransport(fail_handler)
        return real_client_cls(*args, **kwargs)

    monkeypatch.setattr("focus_os.services.ebay.httpx.Client", _patched_client)

    with TestClient(app) as c:
        ingest = c.post(
            "/api/v1/ebay/ingest",
            files=[("files", ("speaker.jpg", _make_product_photo_bytes(), "image/jpeg"))],
            data={"item_hint": "JBL Flip 6 Speaker"},
        )
        listing_id = ingest.json()["id"]
        pub = c.post(
            f"/api/v1/ebay/listings/{listing_id}/approve-publish",
            json={"mode": "publish"},
        )
        assert pub.status_code == 200
        failed = pub.json()
        assert failed["status"] == "publish_failed"
        assert "503" in failed["publish_error"]
        assert "top-secret-token" not in failed["publish_error"]


def test_reject_listing_updates_both_listing_and_approval(client: TestClient) -> None:
    ingest = client.post(
        "/api/v1/ebay/ingest",
        files=[("files", ("book.jpg", _make_product_photo_bytes(), "image/jpeg"))],
        data={"item_hint": "Clean Code Hardcover Book"},
    )
    assert ingest.status_code == 201
    listing = ingest.json()
    listing_id = listing["id"]

    rej = client.post(
        f"/api/v1/ebay/listings/{listing_id}/reject",
        json={"notes": "Keep for now"},
    )
    assert rej.status_code == 200
    assert rej.json()["status"] == "rejected"

    appr_resp = client.get("/api/v1/approvals", params={"kind": "ebay_listing"})
    appr = next(item for item in appr_resp.json() if item["id"] == listing["approval_id"])
    assert appr["status"] == "rejected"
    assert appr["decision_notes"] == "Keep for now"

    # Rejected listing cannot be published later.
    pub = client.post(
        f"/api/v1/ebay/listings/{listing_id}/approve-publish",
        json={"mode": "draft_only"},
    )
    assert pub.status_code == 409


def test_sync_inbox_burst_grouping_and_sha256_dedup(
    client: TestClient, test_settings: Settings
) -> None:
    inbox = test_settings.ebay_inbox_dir
    inbox.mkdir(parents=True, exist_ok=True)
    now = time.time()

    p1 = inbox / "item_a_front.jpg"
    p2 = inbox / "item_a_back.jpg"
    p3 = inbox / "item_b_solo.jpg"
    p1.write_bytes(_make_product_photo_bytes(bg_rgb=(70, 70, 70)))
    p2.write_bytes(_make_product_photo_bytes(bg_rgb=(80, 75, 70)))
    p3.write_bytes(_make_product_photo_bytes(bg_rgb=(60, 65, 80)))

    # Burst 1: p1 & p2 within 30s (< ebay_burst_seconds=180).
    os.utime(p1, (now - 800, now - 800))
    os.utime(p2, (now - 770, now - 770))
    # Burst 2: p3 much later.
    os.utime(p3, (now, now))

    run1 = client.post("/api/v1/ebay/sync-inbox")
    assert run1.status_code == 200, run1.text
    body1 = run1.json()
    assert body1["processed_count"] == 2
    assert body1["skipped_count"] == 0
    photo_counts = sorted(len(item["photos"]) for item in body1["listings"])
    assert photo_counts == [1, 2]
    assert any("osxphotos" in note.lower() for note in body1["notes"])

    # Second run skips all 3 via SHA-256 in intake_media.
    run2 = client.post("/api/v1/ebay/sync-inbox")
    assert run2.status_code == 200
    body2 = run2.json()
    assert body2["processed_count"] == 0
    assert body2["skipped_count"] == 3


def test_draft_resale_listing_gemini_provider_and_fallback(
    tmp_path: Path, tmp_vault: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cfg = Settings(
        db_path=tmp_path / "llm.db",
        vault_path=tmp_vault,
        llm_provider="gemini",
        gemini_api_key="test-key",
    )

    def fake_post(*args: Any, **kwargs: Any) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {
                        "content": {
                            "parts": [
                                {
                                    "text": json.dumps(
                                        {
                                            "title": "Nintendo Switch OLED Console",
                                            "brand": "Nintendo",
                                            "model_name": "Switch OLED",
                                            "category": "Electronics",
                                            "suggested_price": 225,
                                            "min_comp_price": 195,
                                            "max_comp_price": 255,
                                            "shipping_tier": "DHL Paket 5kg (6.99 EUR)",
                                            "description": "Tested console with dock.",
                                        }
                                    )
                                }
                            ]
                        }
                    }
                ]
            },
            request=httpx.Request("POST", "https://example.invalid"),
        )

    monkeypatch.setattr("focus_os.services.ebay.httpx.post", fake_post)
    draft = draft_resale_listing(
        settings=cfg,
        item_hint="Switch OLED",
        condition="USED_GOOD",
        listing_format="FIXED_PRICE",
    )
    assert draft.provider_used == "gemini"
    assert draft.title == "Nintendo Switch OLED Console"
    assert draft.suggested_price == 225.0
    assert "light-balanced" in draft.description.lower()

    def boom_post(*args: Any, **kwargs: Any) -> httpx.Response:
        raise httpx.ConnectError("offline")

    monkeypatch.setattr("focus_os.services.ebay.httpx.post", boom_post)
    fallback = draft_resale_listing(
        settings=cfg,
        item_hint="Nintendo Switch OLED",
        condition="USED_GOOD",
        listing_format="AUCTION",
    )
    assert fallback.provider_used == "heuristic"
    assert fallback.brand == "Nintendo"


@pytest.mark.asyncio
async def test_ebay_mcp_tools_and_a4_refusal_and_resource(
    db: Database, test_settings: Settings, tmp_path: Path
) -> None:
    mcp = create_mcp_server(db, test_settings)

    img_path = tmp_path / "mcp_camera.jpg"
    img_path.write_bytes(_make_product_photo_bytes())

    drafted = await mcp.call_tool(
        "draft_resale_from_files",
        {
            "file_paths": [str(img_path)],
            "item_hint": "Fujifilm X-T30 Camera",
            "condition": "USED_GOOD",
            "listing_format": "AUCTION",
        },
    )
    assert drafted.structured_content is not None
    listing = drafted.structured_content
    listing_id = listing["id"]
    assert listing["status"] == "pending_approval"
    assert listing["source"] == "mcp"
    assert listing["brand"] == "Fujifilm"
    assert listing["category"] == "Camera & Photo"

    # Mandatory A4 refusal when confirm_a4_approval=False (default).
    with pytest.raises(ToolError, match="A4 human approval"):
        await mcp.call_tool(
            "publish_resale_listing",
            {"listing_id": listing_id, "confirm_a4_approval": False, "mode": "draft_only"},
        )

    # Confirming A4 approval succeeds cleanly.
    published = await mcp.call_tool(
        "publish_resale_listing",
        {
            "listing_id": listing_id,
            "confirm_a4_approval": True,
            "mode": "draft_only",
            "notes": "Confirmed by user",
        },
    )
    assert published.structured_content is not None
    assert published.structured_content["status"] == "draft_saved"

    listed = await mcp.call_tool("list_resale_listings", {"status": "draft_saved", "limit": 10})
    assert listed.structured_content is not None
    items = listed.structured_content["result"]
    assert any(item["id"] == listing_id for item in items)

    # Inbox sync tool.
    inbox = test_settings.ebay_inbox_dir
    inbox.mkdir(parents=True, exist_ok=True)
    (inbox / "mcp_drop_item.jpg").write_bytes(_make_product_photo_bytes())
    synced = await mcp.call_tool("sync_ebay_dropzone", {})
    assert synced.structured_content is not None
    assert synced.structured_content["processed_count"] == 1

    # Resource focus://ebay/recent.
    resource_res = await mcp.read_resource("focus://ebay/recent")
    contents = resource_res.contents
    assert len(contents) >= 1
    recent_data = json.loads(str(contents[0].content))
    assert len(recent_data) == 2
    assert any(item["id"] == listing_id for item in recent_data)
