# `approvals.py` — `A4` Human-in-the-Loop Approval Gate

## Purpose
Manages `approval_items` for irreversible external actions (emails, eBay listings, document filing, external actions) with an append-only JSON audit trail.

## Invariants
- Every new approval starts as `pending` with a `created` audit entry.
- `decide_approval` rejects non-`pending` items with `ApprovalAlreadyDecidedError` (HTTP `409`).
- Optional `edited_payload` replaces `payload` prior to recording approval and flags `payload_edited: true` in `audit_log`.
- Never executes external side effects automatically.
