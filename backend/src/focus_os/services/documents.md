# `documents.py` — Documents Photo Drop-Zone

## Purpose
Turns raw phone photos of letters and multi-page paperwork into calm, searchable, organized records:
- **OpenCV scan enhancement (`enhance_document_page`)**: EXIF auto-orient, safe 4-corner perspective crop (only 25%–95% rectangular quads), gentle auto-deskew (`0.6°..15°`), and shadow-free crisp B&W scan normalization (or balanced color enhancement).
- **Multi-page searchable PDF (`build_searchable_pdf`)**: Uses Tesseract (`eng+deu` when `deu` is installed, else `eng`) + `pypdf.PdfWriter` with automatic `Page X of Y` / `Seite X von Y` reordering, atomic writes, and a zero-dependency Pillow PDF fallback.
- **Scary-letter triage (`classify_document`)**: Pluggable LLM provider with an offline DE+EN heuristic extractor for category, sender, document date, deadline, plain-language summary, action required, 2-minute first step, and confidence.
- **Organized filing & integrations**: Files PDFs under `<documents_output_dir>/<Year>/<Category>/<YYYY-MM-DD>_<Sender>_<Slug>.pdf` without overwriting, saves a PNG preview thumbnail, writes an auto-indexed `Focus/Documents/...md` Vault note, creates a deadline/action task when warranted, and queues an `A4` `document_filing` approval card when `confidence < documents_auto_approve_threshold`.
- **Idempotent drop-zone sync (`sync_document_dropzone`)**: Scans `documents_inbox_dir` (SHA-256 deduplicated in `intake_media`, burst-grouped by `mtime`) plus an optional `osxphotos` Apple Photos album adapter that degrades gracefully with notes when unavailable.

## Invariants
- Never overwrites an existing filed PDF (collision suffixes `-2`, `-3`, ...).
- File serving and deletion are strictly path-jailed inside `settings.documents_output_dir`.
- Blank or unreadable low-OCR scans drop confidence to `0.65`, automatically triggering an `A4` review item.
