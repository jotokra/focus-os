---
id: p3-01
title: Documents Photo Drop-Zone: OpenCV B&W OCR PDF, Scary-Letter triage, folder/Photos sync, and MCP
status: done
lane: done
parent: root
depends_on: [p2-01]
parallel_safe: true
---
Implement `services/documents.py` (+ `documents.md`), `routers/documents.py`, `mcp_server/tools_documents.py`, and `tests/test_documents.py`: EXIF normalize, OpenCV quadrilateral crop/deskew + shadow-free high-contrast B&W scan filter, multi-page searchable OCR PDF (Tesseract + pypdf with Pillow fallback), DE+EN Scary-Letter triage (sender, category, deadline, 2-min Step 1), organized filing (`<output>/<Year>/<Category>/<YYYY-MM-DD>_<Sender>_<Slug>.pdf`), Vault note + task/A4 card creation, watched inbox + optional Apple Photos `osxphotos` adapter, and 4 new MCP tools + `focus://documents/recent`.
