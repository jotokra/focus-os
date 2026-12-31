"""Shared Pydantic v2 domain and API schemas for Focus OS."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

TaskStatus = Literal["todo", "in_progress", "done", "archived"]
FocusMode = Literal["pomodoro", "body_double"]
FocusSessionStatus = Literal["active", "paused", "completed", "cancelled"]
ApprovalKind = Literal["email_cancel", "document_filing", "ebay_listing", "external_action"]
ApprovalStatus = Literal["pending", "approved", "rejected", "executed"]
VaultSearchMode = Literal["hybrid", "fts", "semantic"]


class TaskCreate(BaseModel):
    title: str = Field(min_length=1, max_length=240)
    notes: str = ""
    is_top3: bool = False
    is_quick_win: bool = False
    est_minutes: int = Field(default=15, ge=1, le=480)
    buffer_minutes: int = Field(default=5, ge=0, le=240)
    first_step: str = ""
    due_at: str | None = None
    source_dump_id: str | None = None
    vault_path: str | None = None


class TaskUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=240)
    notes: str | None = None
    status: TaskStatus | None = None
    is_top3: bool | None = None
    is_quick_win: bool | None = None
    est_minutes: int | None = Field(default=None, ge=1, le=480)
    buffer_minutes: int | None = Field(default=None, ge=0, le=240)
    first_step: str | None = None
    due_at: str | None = None


class TaskOut(BaseModel):
    id: str
    title: str
    notes: str = ""
    status: TaskStatus = "todo"
    is_top3: bool = False
    is_quick_win: bool = False
    est_minutes: int = 15
    buffer_minutes: int = 5
    realistic_minutes: int = 20
    first_step: str = ""
    due_at: str | None = None
    source_dump_id: str | None = None
    vault_path: str | None = None
    created_at: str
    updated_at: str
    completed_at: str | None = None


class FocusCheckin(BaseModel):
    at: str
    note: str
    next_step: str = ""


class FocusSessionStart(BaseModel):
    task_id: str | None = None
    task_title: str = ""
    mode: FocusMode = "pomodoro"
    duration_minutes: int = Field(default=25, ge=1, le=120)
    current_step: str = ""


class FocusSessionCheckinIn(BaseModel):
    note: str = Field(min_length=1, max_length=500)
    step_done: bool = False
    next_step: str = ""


class FocusSessionCompleteIn(BaseModel):
    outcome: str = ""
    mark_task_done: bool = False


class FocusSessionOut(BaseModel):
    id: str
    task_id: str | None = None
    task_title: str = ""
    mode: FocusMode = "pomodoro"
    duration_minutes: int = 25
    status: FocusSessionStatus = "active"
    current_step: str = ""
    checkins: list[FocusCheckin] = Field(default_factory=list)
    outcome: str = ""
    started_at: str
    ends_at: str
    completed_at: str | None = None


class CalendarEventIn(BaseModel):
    id: str | None = None
    title: str = Field(min_length=1, max_length=240)
    start_at: str
    end_at: str
    all_day: bool = False
    location: str = ""
    source: str = "manual"
    notes: str = ""


class CalendarEventOut(BaseModel):
    id: str
    title: str
    start_at: str
    end_at: str
    all_day: bool = False
    location: str = ""
    source: str = "manual"
    notes: str = ""
    updated_at: str


class CalendarSyncRequest(BaseModel):
    events: list[CalendarEventIn] = Field(default_factory=list)
    replace_source: str | None = None


class BrainDumpCreate(BaseModel):
    raw_text: str = Field(min_length=1, max_length=20000)
    source: str = "web"
    auto_create_tasks: bool = True
    save_to_vault: bool = True


class TriagedTaskSuggestion(BaseModel):
    title: str
    est_minutes: int = Field(default=15, ge=1, le=480)
    buffer_minutes: int = Field(default=5, ge=0, le=240)
    first_step: str
    is_top3: bool = False
    is_quick_win: bool = False


class BrainDumpOut(BaseModel):
    id: str
    raw_text: str
    source: str
    status: str
    summary: str
    provider_used: str = "heuristic"
    quick_win_step: str = ""
    suggestions: list[TriagedTaskSuggestion] = Field(default_factory=list)
    created_tasks: list[TaskOut] = Field(default_factory=list)
    vault_path: str | None = None
    created_at: str


class VaultSearchHit(BaseModel):
    rel_path: str
    title: str
    score: float
    excerpt: str
    frontmatter: dict[str, Any] = Field(default_factory=dict)
    headings: list[str] = Field(default_factory=list)


class VaultSearchResponse(BaseModel):
    query: str
    mode: VaultSearchMode
    total_indexed: int
    hits: list[VaultSearchHit] = Field(default_factory=list)


class VaultNoteOut(BaseModel):
    rel_path: str
    title: str
    content: str
    frontmatter: dict[str, Any] = Field(default_factory=dict)
    word_count: int = 0


class VaultAppendRequest(BaseModel):
    rel_path: str = Field(min_length=1, max_length=400)
    markdown: str = Field(min_length=1, max_length=50000)
    heading: str | None = None


class VaultIndexStats(BaseModel):
    vault_path: str
    indexed_count: int
    updated_count: int
    removed_count: int
    duration_ms: float


class ApprovalCreate(BaseModel):
    kind: ApprovalKind
    title: str = Field(min_length=1, max_length=240)
    summary: str = ""
    payload: dict[str, Any] = Field(default_factory=dict)
    preview_paths: list[str] = Field(default_factory=list)


class ApprovalDecisionIn(BaseModel):
    decision: Literal["approved", "rejected"]
    notes: str = ""
    edited_payload: dict[str, Any] | None = None


class ApprovalOut(BaseModel):
    id: str
    kind: ApprovalKind
    title: str
    summary: str
    status: ApprovalStatus
    payload: dict[str, Any] = Field(default_factory=dict)
    preview_paths: list[str] = Field(default_factory=list)
    decision_notes: str = ""
    audit_log: list[dict[str, Any]] = Field(default_factory=list)
    created_at: str
    decided_at: str | None = None
    executed_at: str | None = None


class DoneItem(BaseModel):
    kind: Literal["task", "focus_session", "calendar", "note"]
    title: str
    completed_at: str
    detail: str = ""


class DoneListResponse(BaseModel):
    date: str
    count: int
    items: list[DoneItem] = Field(default_factory=list)


class TodayDashboardResponse(BaseModel):
    date: str
    top3: list[TaskOut] = Field(default_factory=list)
    quick_win: TaskOut | None = None
    other_tasks: list[TaskOut] = Field(default_factory=list)
    calendar: list[CalendarEventOut] = Field(default_factory=list)
    active_session: FocusSessionOut | None = None
    done_today_count: int = 0
    pending_approvals_count: int = 0


class WorkflowTriggerRequest(BaseModel):
    workflow_name: str = Field(min_length=1, max_length=120)
    params: dict[str, Any] = Field(default_factory=dict)


class WorkflowRunOut(BaseModel):
    id: str
    workflow_name: str
    trigger_source: str
    status: str
    params: dict[str, Any] = Field(default_factory=dict)
    result: dict[str, Any] = Field(default_factory=dict)
    error_detail: str = ""
    recovery_hint: str = ""
    attempt_count: int = 1
    started_at: str
    finished_at: str | None = None


RitualKind = Literal["morning_briefing", "evening_done_list", "adhd_tax_audit"]
EmailFolder = Literal["inbox", "sent"]
SubscriptionCadence = Literal["monthly", "yearly", "trial", "unknown"]
SubscriptionConfidence = Literal["verified", "uncertain"]
SubscriptionStatus = Literal["detected", "queued_cancel", "kept", "cancelled"]


class RitualScheduleOut(BaseModel):
    workflow_name: str
    display_name: str
    description: str = ""
    enabled: bool = True
    cron_expr: str
    catchup_window_minutes: int = 180
    last_slot_key: str | None = None
    last_run_id: str | None = None
    last_run_at: str | None = None
    last_status: str | None = None
    last_error: str = ""
    next_run_at: str | None = None
    updated_at: str


class RitualScheduleUpdate(BaseModel):
    enabled: bool | None = None
    cron_expr: str | None = None
    catchup_window_minutes: int | None = Field(default=None, ge=0, le=1440)


class BriefingOut(BaseModel):
    id: str
    kind: Literal["morning_briefing", "evening_done_list"]
    date: str
    headline: str
    markdown: str
    payload: dict[str, Any] = Field(default_factory=dict)
    vault_path: str | None = None
    degraded_notes: list[str] = Field(default_factory=list)
    created_at: str


class EmailMessageIn(BaseModel):
    id: str | None = None
    folder: EmailFolder = "inbox"
    sender: str = Field(min_length=1, max_length=240)
    subject: str = Field(min_length=1, max_length=320)
    snippet: str = ""
    received_at: str
    is_unread: bool = False


class EmailMessageOut(BaseModel):
    id: str
    folder: EmailFolder = "inbox"
    sender: str
    subject: str
    snippet: str = ""
    received_at: str
    is_unread: bool = False
    has_promise: bool = False
    promise_text: str = ""
    updated_at: str


class EmailSyncRequest(BaseModel):
    messages: list[EmailMessageIn] = Field(default_factory=list)
    replace_folder: EmailFolder | None = None


class SubscriptionFindingOut(BaseModel):
    id: str
    vendor: str
    amount: float | None = None
    currency: str = "EUR"
    cadence: SubscriptionCadence = "monthly"
    monthly_estimate: float | None = None
    confidence: SubscriptionConfidence = "verified"
    evidence_email_id: str | None = None
    evidence_subject: str = ""
    status: SubscriptionStatus = "detected"
    approval_id: str | None = None
    created_at: str
    updated_at: str


class AdhdTaxReportOut(BaseModel):
    total_findings: int = 0
    verified_monthly_total: float = 0.0
    currency: str = "EUR"
    uncertain_count: int = 0
    pending_cancel_count: int = 0
    findings: list[SubscriptionFindingOut] = Field(default_factory=list)


class NotifyResultOut(BaseModel):
    sent: bool
    channels: list[str] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)


DocumentCategory = Literal[
    "Insurance",
    "Tax",
    "Finance",
    "Health",
    "Housing",
    "Utilities",
    "Work",
    "General",
]


class DocumentOut(BaseModel):
    id: str
    title: str
    sender: str = "Unknown"
    category: str = "General"
    doc_date: str
    summary: str = ""
    action_required: str = ""
    deadline: str | None = None
    first_step: str = ""
    confidence: float = 0.85
    page_count: int = 1
    ocr_engine: str = "none"
    ocr_excerpt: str = ""
    pdf_path: str
    pdf_url: str = ""
    preview_url: str | None = None
    vault_path: str | None = None
    task_id: str | None = None
    approval_id: str | None = None
    source: str = "upload"
    created_at: str


class DocumentSyncResultOut(BaseModel):
    processed_count: int = 0
    skipped_count: int = 0
    documents: list[DocumentOut] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)


ResaleCondition = Literal[
    "NEW",
    "OPEN_BOX",
    "USED_EXCELLENT",
    "USED_GOOD",
    "USED_ACCEPTABLE",
    "FOR_PARTS",
]
ResaleFormat = Literal["AUCTION", "FIXED_PRICE"]
ResaleStatus = Literal[
    "pending_approval",
    "approved",
    "published",
    "draft_saved",
    "rejected",
    "publish_failed",
]


class ResalePhotoPair(BaseModel):
    index: int
    before_url: str
    after_url: str
    width: int = 0
    height: int = 0
    adjustments: list[str] = Field(default_factory=list)


class ResaleListingOut(BaseModel):
    id: str
    title: str
    brand: str = ""
    model_name: str = ""
    category: str = "Electronics"
    condition: ResaleCondition = "USED_GOOD"
    listing_format: ResaleFormat = "AUCTION"
    description: str = ""
    suggested_price: float = 0.0
    min_comp_price: float | None = None
    max_comp_price: float | None = None
    currency: str = "EUR"
    shipping_tier: str = "DHL Paket 5kg (6.99 EUR)"
    marketplace: str = "EBAY_DE"
    status: ResaleStatus = "pending_approval"
    photos: list[ResalePhotoPair] = Field(default_factory=list)
    vault_path: str | None = None
    approval_id: str | None = None
    ebay_sku: str | None = None
    ebay_offer_id: str | None = None
    ebay_listing_id: str | None = None
    ebay_listing_url: str | None = None
    publish_error: str = ""
    source: str = "upload"
    created_at: str
    updated_at: str


class ResaleListingUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=80)
    brand: str | None = None
    model_name: str | None = None
    category: str | None = None
    condition: ResaleCondition | None = None
    listing_format: ResaleFormat | None = None
    description: str | None = None
    suggested_price: float | None = Field(default=None, ge=0.0, le=100000.0)
    shipping_tier: str | None = None


class ResalePublishRequest(BaseModel):
    mode: Literal["publish", "draft_only"] = "publish"
    notes: str = ""
    edits: ResaleListingUpdate | None = None


class ResaleRejectRequest(BaseModel):
    notes: str = ""


class ResaleSyncResultOut(BaseModel):
    processed_count: int = 0
    skipped_count: int = 0
    listings: list[ResaleListingOut] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)


class HealthResponse(BaseModel):
    status: Literal["ok"] = "ok"
    version: str
    db_ok: bool
    vault_exists: bool
    vault_indexed_count: int
    mcp_endpoint: str = "/mcp"
