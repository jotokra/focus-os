---
id: p4-01
title: eBay Photo Drop-Zone: deterministic photo polisher, AI listing drafter, A4 publish gate, and MCP
status: done
lane: done
parent: root
depends_on: [p3-01]
parallel_safe: true
---
Implement `services/ebay.py` (+ `ebay.md`), `routers/ebay.py`, `mcp_server/tools_ebay.py`, and `tests/test_ebay.py`: deterministic lighting/white-balance/exposure/clarity photo polisher preserving original item flaws (Before/After JPEGs), AI + offline item identification & price comp drafter, Vault note in `Focus/eBay/`, mandatory `A4` approval card (`kind="ebay_listing"`), eBay Sell/Inventory REST API connector (`EBAY_DE` sandbox/prod), watched inbox + optional Apple Photos `Inbox-eBay` sync, and 4 new MCP tools + `focus://ebay/recent`.
