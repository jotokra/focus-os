# `ebay.py` — eBay / Resale Photo Drop-Zone

## Purpose
Turns raw product photos into honest, ready-to-review resale listings gated behind mandatory `A4` approval:
- **Deterministic photo polisher (`polish_product_photo`)**: EXIF auto-orient, longest-side cap (`1600px`), conservative gray-world white balance (clamped gains `0.85..1.18`), gentle gamma exposure lift when dark (`mean_luminance < 115`), subtle LAB-space CLAHE micro-contrast (`clipLimit=1.4`, `tileGridSize=(8,8)`), and mild unsharp mask (`radius=1.2, percent=85, threshold=3`). **Never** uses generative AI or inpainting — real scratches, scuffs, and serial numbers remain unaltered.
- **Listing drafter (`draft_resale_listing`)**: Pluggable Vision/Text LLM (`anthropic_proxy` / `gemini` / `auto`) with an offline heuristic fallback using item hint, filenames, and optional Tesseract label OCR. Produces <=80-char title, brand, model, category, condition, format, suggested price + comp range, shipping tier, and an honesty-noted description.
- **Mandatory `A4` gate (`ingest_resale_photos`)**: Always creates listings with `status="pending_approval"`, saves both `before_{idx}.jpg` and `after_{idx}.jpg` (JPEG quality 90), creates a linked `ebay_listing` card in `approval_items`, and writes a Vault note under `Focus/eBay/YYYY-MM-DD_<slug>.md`. Never auto-publishes.
- **eBay Sell / Inventory REST connector (`approve_and_publish_listing`)**: Applies optional edits, approves the linked `A4` item, saves `ebay_payload.json` locally when `mode="draft_only"` or `FOCUS_EBAY_ACCESS_TOKEN` is unset, or executes the 3-step Inventory/Offer/Publish API (`PUT /inventory_item/{sku}` → `POST /offer` → `POST /offer/{offerId}/publish`). Marks `approval_items` as `executed` and appends the live URL to the Vault note on success; degrades cleanly to `publish_failed` on HTTP/network errors.
- **Drop-zone sync (`sync_ebay_dropzone`)**: Scans `settings.ebay_inbox_dir` (SHA-256 deduplicated in `intake_media`, burst-grouped within `settings.ebay_burst_seconds`) plus an optional `osxphotos` adapter for `settings.photos_ebay_album`.

## Invariants
- Never redraws or inpaints item pixels; `"Original item flaws preserved"` is always recorded in `adjustments`.
- Photo serving and deletion are strictly path-jailed inside `settings.ebay_output_dir`.
- Published and rejected listings reject further edits or duplicate publish calls with HTTP 409 (`ResaleStateError`).
- MCP `publish_resale_listing` refuses to execute unless `confirm_a4_approval=True`.
