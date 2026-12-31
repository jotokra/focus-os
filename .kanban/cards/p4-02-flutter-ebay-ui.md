---
id: p4-02
title: Flutter eBay Drop-Zone & Before/After A4 Approval UI
status: done
lane: done
parent: root
depends_on: [p4-01]
parallel_safe: true
---
Add `/ebay` route and `features/ebay/` (reachable via Today "Sell Item" and Approvals link, keeping 5 calm bottom-nav tabs): multi-photo picker, item hint/condition/format selectors, Before vs After photo preview cards with editable listing fields, 1-tap `Approve & Publish` / `Save as eBay Draft` / `Reject`, full widget + WCAG 2.1 AA tests across all 7 routes, and rebuilt Flutter Web bundle.
