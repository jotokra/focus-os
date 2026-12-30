"""Brain-dump capture, pluggable AI/heuristic ADHD triage, Vault Inbox save, and task creation."""

from __future__ import annotations

import json
import re
import uuid
from datetime import UTC, datetime
from typing import Any

import httpx

from focus_os.config import Settings
from focus_os.db import Database
from focus_os.models import (
    BrainDumpCreate,
    BrainDumpOut,
    TaskOut,
    TriagedTaskSuggestion,
)
from focus_os.services.vault import VaultService

_BULLET_PREFIX_RE = re.compile(r"^\s*(?:[-*•]\s*(?:\[[ xX]\]\s*)?|\d+[.)]\s+)")
_FILLER_PREFIX_RE = re.compile(
    r"^(?:i\s+(?:really\s+)?(?:need|have|got|want)\s+to\s+|"
    r"(?:need|have|got)\s+to\s+|"
    r"don'?t\s+forget\s+to\s+|"
    r"remember\s+to\s+|"
    r"please\s+|"
    r"must\s+|"
    r"should\s+|"
    r"also\s+|"
    r"maybe\s+|"
    r"plus\s+)",
    re.IGNORECASE,
)
_SENTENCE_SPLIT_RE = re.compile(r"(?:[.!?]+\s+|;\s+)")
_CLAUSE_SPLIT_RE = re.compile(
    r"(?:,\s+(?:and\s+)?|\s+and\s+(?:also\s+)?|\s+also\s+)"
    r"(?=(?:need|must|should|call|email|send|fix|buy|order|pay|book|schedule|"
    r"check|write|draft|review|update|clean|submit|reply|cancel|text|remind|finish|prepare|"
    r"return|pick\s+up|drop\s+off|file|sort|pack|backup|renew|research)\b)",
    re.IGNORECASE,
)
_SLUG_RE = re.compile(r"[^a-z0-9]+")

_URGENT_KEYWORDS: tuple[str, ...] = (
    "urgent",
    "asap",
    "today",
    "deadline",
    "overdue",
    "tax",
    "taxes",
    "bill",
    "rent",
    "pay",
    "doctor",
    "vet",
    "flight",
    "cancel",
    "important",
    "must",
    "broken",
    "outage",
    "down",
    "tomorrow",
    "before",
    "submit",
    "interview",
    "client",
    "invoice",
)
_TINY_KEYWORDS: tuple[str, ...] = (
    "text",
    "ping",
    "remind",
    "check",
    "reply",
    "confirm",
    "log",
    "cancel",
    "grab",
    "renew",
    "unsubscribe",
)
_SHORT_KEYWORDS: tuple[str, ...] = (
    "call",
    "email",
    "send",
    "buy",
    "order",
    "pay",
    "book",
    "schedule",
    "submit",
    "return",
    "pick up",
    "drop off",
    "list",
    "file",
)
_LONG_KEYWORDS: tuple[str, ...] = (
    "build",
    "implement",
    "refactor",
    "migrate",
    "taxes",
    "audit",
    "deep clean",
    "redesign",
    "architecture",
    "write report",
)

_TRIAGE_SYSTEM_PROMPT = (
    "You are Focus OS, an ADHD-friendly task triage assistant. "
    "Split messy brain-dump text into concrete actionable tasks. "
    "Return ONLY strict JSON matching: "
    '{"summary": str, "quick_win_step": str, "suggestions": ['
    '{"title": str, "est_minutes": int, "buffer_minutes": int, '
    '"first_step": str, "is_top3": bool, "is_quick_win": bool}]}. '
    "Rules: at most 3 items have is_top3=true, exactly 1 easiest item has is_quick_win=true, "
    "buffer_minutes is ~33% of est_minutes (minimum 5), first_step is a concrete 2-minute start."
)


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _iso_utc(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def _make_slug(text: str, max_words: int = 5) -> str:
    words = text.lower().split()[:max_words]
    slug = _SLUG_RE.sub("-", " ".join(words)).strip("-")
    return slug[:48] or "dump"


def _estimate_minutes(title: str) -> tuple[int, int]:
    low = title.lower()
    if any(k in low for k in _LONG_KEYWORDS):
        est = 45
    elif any(k in low for k in _TINY_KEYWORDS):
        est = 5
    elif any(k in low for k in _SHORT_KEYWORDS):
        est = 15
    else:
        est = 25
    buf = max(5, round(est * 0.33))
    return est, buf


def _make_first_step(title: str) -> str:
    low = title.lower()
    if any(k in low for k in ("call", "phone", "ring")):
        return "Find the phone number and open the dialer."
    if any(k in low for k in ("email", "reply", "send", "text", "ping")):
        return "Open the message app and start a rough 2-line draft."
    if any(k in low for k in ("buy", "order", "shop", "pick up")):
        return "Open the store page or list and add the item."
    if any(k in low for k in ("pay", "bill", "invoice", "rent", "tax")):
        return "Open the billing portal or pull out the invoice."
    if any(k in low for k in ("cancel", "unsubscribe", "renew")):
        return "Search your inbox for the account name to open its manage link."
    if any(k in low for k in ("fix", "debug", "repair", "broken")):
        return "Open the issue and write down the exact symptom in one line."
    if any(k in low for k in ("write", "draft", "document", "report", "plan")):
        return "Create a blank note and jot down 3 rough bullet points."
    if any(k in low for k in ("clean", "tidy", "organize", "sort", "pack")):
        return "Set a 2-minute timer and handle just the first 3 items."
    if any(k in low for k in ("book", "schedule", "appointment")):
        return "Open your calendar and pick 2 open time slots."
    short_title = title[:80].rstrip()
    return f"Spend 2 minutes opening everything needed for: {short_title}."


def _clean_item(raw: str) -> str:
    item = _BULLET_PREFIX_RE.sub("", raw).strip()
    item = item.strip(" \t\r\n.,;:-")
    while True:
        stripped = _FILLER_PREFIX_RE.sub("", item).strip()
        if stripped == item:
            break
        item = stripped
    item = item.strip(" \t\r\n.,;:-")
    if not item:
        return ""
    item = item[0].upper() + item[1:]
    if len(item) > 240:
        item = item[:237].rstrip() + "..."
    return item


def _split_candidates(raw_text: str) -> list[str]:
    candidates: list[str] = []
    seen: set[str] = set()

    def _add(part: str) -> None:
        cleaned = _clean_item(part)
        if len(cleaned) < 3:
            return
        key = cleaned.lower()
        if key not in seen:
            seen.add(key)
            candidates.append(cleaned)

    for line in raw_text.splitlines():
        raw_line = line.strip()
        if not raw_line:
            continue
        is_bullet = bool(_BULLET_PREFIX_RE.match(raw_line))
        if is_bullet:
            _add(raw_line)
            continue
        for sent in _SENTENCE_SPLIT_RE.split(raw_line):
            for clause in _CLAUSE_SPLIT_RE.split(sent):
                _add(clause)

    if not candidates:
        fallback = _clean_item(raw_text) or raw_text.strip()[:120]
        if fallback:
            candidates.append(fallback)
    return candidates


def _importance_score(title: str, index: int) -> float:
    low = title.lower()
    score = 0.0
    for kw in _URGENT_KEYWORDS:
        if kw in low:
            score += 2.0
    if "!" in title:
        score += 1.0
    # Gentle tie-break favoring earlier mentions.
    score += max(0.0, 0.5 - index * 0.02)
    return score


def triage_heuristic(raw_text: str) -> tuple[str, list[TriagedTaskSuggestion], str]:
    """Deterministic ADHD-friendly brain-dump parser requiring zero network access."""
    items = _split_candidates(raw_text)
    suggestions: list[TriagedTaskSuggestion] = []
    for title in items:
        est, buf = _estimate_minutes(title)
        suggestions.append(
            TriagedTaskSuggestion(
                title=title,
                est_minutes=est,
                buffer_minutes=buf,
                first_step=_make_first_step(title),
                is_top3=False,
                is_quick_win=False,
            )
        )

    if not suggestions:
        return "No actionable items extracted.", [], ""

    ranked_indices = sorted(
        range(len(suggestions)),
        key=lambda i: _importance_score(suggestions[i].title, i),
        reverse=True,
    )
    for idx in ranked_indices[:3]:
        suggestions[idx].is_top3 = True

    qw_idx = min(
        range(len(suggestions)),
        key=lambda i: (suggestions[i].est_minutes, len(suggestions[i].title), i),
    )
    suggestions[qw_idx].is_quick_win = True
    quick_win = suggestions[qw_idx]

    top_titles = ", ".join(s.title for s in suggestions if s.is_top3)
    summary = (
        f"Captured {len(suggestions)} item(s). Top focus: {top_titles}. "
        f"Quick Win: {quick_win.title} "
        f"({quick_win.est_minutes}m + {quick_win.buffer_minutes}m buffer)."
    )
    return summary, suggestions, quick_win.first_step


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


def _validate_llm_triage(payload: dict[str, Any]) -> tuple[str, list[TriagedTaskSuggestion], str]:
    raw_suggestions = payload.get("suggestions")
    if not isinstance(raw_suggestions, list) or not raw_suggestions:
        raise ValueError("LLM response missing suggestions list.")
    parsed: list[TriagedTaskSuggestion] = []
    top3_count = 0
    qw_seen = False
    for item in raw_suggestions:
        if not isinstance(item, dict):
            continue
        est = max(1, min(480, int(item.get("est_minutes", 15))))
        buf = max(5, min(240, int(item.get("buffer_minutes", max(5, round(est * 0.33))))))
        is_top3 = bool(item.get("is_top3", False)) and top3_count < 3
        if is_top3:
            top3_count += 1
        is_qw = bool(item.get("is_quick_win", False)) and not qw_seen
        if is_qw:
            qw_seen = True
        parsed.append(
            TriagedTaskSuggestion(
                title=str(item.get("title", "")).strip()[:240],
                est_minutes=est,
                buffer_minutes=buf,
                first_step=str(item.get("first_step", "")).strip() or "Spend 2 minutes starting.",
                is_top3=is_top3,
                is_quick_win=is_qw,
            )
        )
    parsed = [p for p in parsed if p.title]
    if not parsed:
        raise ValueError("LLM produced no valid task suggestions.")
    if not qw_seen:
        qw = min(parsed, key=lambda s: s.est_minutes)
        qw.is_quick_win = True
    summary = str(payload.get("summary", "")).strip() or f"Captured {len(parsed)} item(s)."
    qw_step = str(payload.get("quick_win_step", "")).strip() or next(
        (p.first_step for p in parsed if p.is_quick_win), ""
    )
    return summary, parsed, qw_step


def _row_to_task_out(row: Any) -> TaskOut:
    est = int(row["est_minutes"])
    buf = int(row["buffer_minutes"])
    return TaskOut(
        id=str(row["id"]),
        title=str(row["title"]),
        notes=str(row["notes"]),
        status=row["status"],
        is_top3=bool(row["is_top3"]),
        is_quick_win=bool(row["is_quick_win"]),
        est_minutes=est,
        buffer_minutes=buf,
        realistic_minutes=est + buf,
        first_step=str(row["first_step"]),
        due_at=row["due_at"],
        source_dump_id=row["source_dump_id"],
        vault_path=row["vault_path"],
        created_at=str(row["created_at"]),
        updated_at=str(row["updated_at"]),
        completed_at=row["completed_at"],
    )


class BrainDumpService:
    """Captures raw brain dumps, triages them into ADHD-ready tasks, and logs raw Vault notes."""

    def __init__(self, db: Database, settings: Settings) -> None:
        self.db = db
        self.settings = settings
        self.vault = VaultService(db, settings)

    def _call_anthropic_proxy(self, raw_text: str) -> tuple[str, list[TriagedTaskSuggestion], str]:
        url = self.settings.llm_proxy_url
        if not url:
            raise ValueError("No llm_proxy_url configured.")
        resp = httpx.post(
            url,
            json={
                "model": self.settings.llm_model,
                "max_tokens": 1024,
                "system": _TRIAGE_SYSTEM_PROMPT,
                "messages": [{"role": "user", "content": raw_text}],
            },
            timeout=self.settings.llm_timeout_seconds,
        )
        resp.raise_for_status()
        data = resp.json()
        blocks = data.get("content", [])
        text = "\n".join(
            str(b.get("text", ""))
            for b in blocks
            if isinstance(b, dict) and b.get("type") == "text"
        )
        return _validate_llm_triage(_extract_json_object(text))

    def _call_gemini(self, raw_text: str) -> tuple[str, list[TriagedTaskSuggestion], str]:
        api_key = self.settings.gemini_api_key
        if not api_key:
            raise ValueError("No gemini_api_key configured.")
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{self.settings.gemini_model}:generateContent"
        )
        resp = httpx.post(
            url,
            params={"key": api_key},
            json={
                "systemInstruction": {"parts": [{"text": _TRIAGE_SYSTEM_PROMPT}]},
                "contents": [{"parts": [{"text": raw_text}]}],
                "generationConfig": {"responseMimeType": "application/json"},
            },
            timeout=self.settings.llm_timeout_seconds,
        )
        resp.raise_for_status()
        data = resp.json()
        text = str(data["candidates"][0]["content"]["parts"][0]["text"])
        return _validate_llm_triage(_extract_json_object(text))

    def _run_triage(self, raw_text: str) -> tuple[str, str, list[TriagedTaskSuggestion], str]:
        provider = self.settings.llm_provider
        attempts: list[tuple[str, Any]] = []
        if provider == "anthropic_proxy":
            attempts = [("anthropic_proxy", self._call_anthropic_proxy)]
        elif provider == "gemini":
            attempts = [("gemini", self._call_gemini)]
        elif provider == "auto":
            attempts = [
                ("anthropic_proxy", self._call_anthropic_proxy),
                ("gemini", self._call_gemini),
            ]

        for name, fn in attempts:
            try:
                summary, suggestions, qw_step = fn(raw_text)
                return name, summary, suggestions, qw_step
            except (httpx.HTTPError, KeyError, IndexError, ValueError, TypeError):
                continue

        summary, suggestions, qw_step = triage_heuristic(raw_text)
        return "heuristic", summary, suggestions, qw_step

    def _save_to_vault(
        self,
        dump_id: str,
        now: datetime,
        raw_text: str,
        source: str,
        provider_used: str,
        summary: str,
        suggestions: list[TriagedTaskSuggestion],
    ) -> str:
        slug = _make_slug(raw_text)
        base_rel = f"Inbox/{now.strftime('%Y-%m-%d_%H%M')}_{slug}.md"
        vault_root = self.settings.vault_path.resolve(strict=False)
        rel_path = base_rel
        if (vault_root / base_rel).exists():
            rel_path = f"Inbox/{now.strftime('%Y-%m-%d_%H%M')}_{slug}-{dump_id[-6:]}.md"

        task_lines = []
        for s in suggestions:
            badges: list[str] = []
            if s.is_top3:
                badges.append("Top 3")
            if s.is_quick_win:
                badges.append("Quick Win")
            badge_str = f" ({', '.join(badges)})" if badges else ""
            task_lines.append(
                f"- [ ] {s.title}{badge_str} — ~{s.est_minutes}m + {s.buffer_minutes}m buffer\n"
                f"  - First step: {s.first_step}"
            )
        tasks_block = "\n".join(task_lines) if task_lines else "- (none)"

        markdown = (
            "---\n"
            f"dump_id: {dump_id}\n"
            f"source: {source}\n"
            f"provider: {provider_used}\n"
            f"created_at: {_iso_utc(now)}\n"
            "tags: [brain-dump, inbox]\n"
            "---\n\n"
            f"# Brain Dump — {now.strftime('%Y-%m-%d %H:%M')}\n\n"
            f"## Summary\n\n{summary}\n\n"
            f"## Raw Capture\n\n{raw_text.strip()}\n\n"
            f"## Triaged Tasks\n\n{tasks_block}\n"
        )
        note = self.vault.append_note(rel_path, markdown)
        return note.rel_path

    def create_dump(self, req: BrainDumpCreate) -> BrainDumpOut:
        """Persist a brain dump, optionally write Inbox note, and insert triaged tasks."""
        now = _utc_now()
        created_at = _iso_utc(now)
        dump_id = f"dump-{uuid.uuid4().hex[:12]}"

        provider_used, summary, suggestions, quick_win_step = self._run_triage(req.raw_text)

        vault_rel_path: str | None = None
        if req.save_to_vault:
            vault_rel_path = self._save_to_vault(
                dump_id=dump_id,
                now=now,
                raw_text=req.raw_text,
                source=req.source,
                provider_used=provider_used,
                summary=summary,
                suggestions=suggestions,
            )

        triage_payload = {
            "provider_used": provider_used,
            "quick_win_step": quick_win_step,
            "suggestions": [s.model_dump() for s in suggestions],
        }

        created_tasks: list[TaskOut] = []
        with self.db.connect() as conn:
            conn.execute(
                """
                INSERT INTO brain_dumps (
                    id, raw_text, source, status, summary, triage_json, vault_path, created_at
                ) VALUES (?, ?, ?, 'triaged', ?, ?, ?, ?)
                """,
                (
                    dump_id,
                    req.raw_text,
                    req.source,
                    summary,
                    json.dumps(triage_payload, ensure_ascii=False),
                    vault_rel_path,
                    created_at,
                ),
            )

            if req.auto_create_tasks and suggestions:
                active_top3 = int(
                    conn.execute(
                        "SELECT COUNT(*) FROM tasks "
                        "WHERE is_top3 = 1 AND status IN ('todo', 'in_progress')"
                    ).fetchone()[0]
                )
                active_qw = int(
                    conn.execute(
                        "SELECT COUNT(*) FROM tasks "
                        "WHERE is_quick_win = 1 AND status IN ('todo', 'in_progress')"
                    ).fetchone()[0]
                )
                top3_remaining = max(0, 3 - active_top3)
                qw_remaining = max(0, 1 - active_qw)

                for sug in suggestions:
                    task_id = f"tsk-{uuid.uuid4().hex[:12]}"
                    set_top3 = 0
                    if sug.is_top3 and top3_remaining > 0:
                        set_top3 = 1
                        top3_remaining -= 1

                    set_qw = 0
                    if sug.is_quick_win and qw_remaining > 0:
                        set_qw = 1
                        qw_remaining -= 1

                    conn.execute(
                        """
                        INSERT INTO tasks (
                            id, title, notes, status, is_top3, is_quick_win,
                            est_minutes, buffer_minutes, first_step, due_at,
                            source_dump_id, vault_path, created_at, updated_at, completed_at
                        ) VALUES (?, ?, '', 'todo', ?, ?, ?, ?, ?, NULL, ?, ?, ?, ?, NULL)
                        """,
                        (
                            task_id,
                            sug.title,
                            set_top3,
                            set_qw,
                            sug.est_minutes,
                            sug.buffer_minutes,
                            sug.first_step,
                            dump_id,
                            vault_rel_path,
                            created_at,
                            created_at,
                        ),
                    )
                    created_tasks.append(
                        TaskOut(
                            id=task_id,
                            title=sug.title,
                            notes="",
                            status="todo",
                            is_top3=bool(set_top3),
                            is_quick_win=bool(set_qw),
                            est_minutes=sug.est_minutes,
                            buffer_minutes=sug.buffer_minutes,
                            realistic_minutes=sug.est_minutes + sug.buffer_minutes,
                            first_step=sug.first_step,
                            due_at=None,
                            source_dump_id=dump_id,
                            vault_path=vault_rel_path,
                            created_at=created_at,
                            updated_at=created_at,
                            completed_at=None,
                        )
                    )

        return BrainDumpOut(
            id=dump_id,
            raw_text=req.raw_text,
            source=req.source,
            status="triaged",
            summary=summary,
            provider_used=provider_used,
            quick_win_step=quick_win_step,
            suggestions=suggestions,
            created_tasks=created_tasks,
            vault_path=vault_rel_path,
            created_at=created_at,
        )

    def list_dumps(self, limit: int = 20) -> list[BrainDumpOut]:
        """Return recent brain dumps ordered newest first with their created tasks."""
        capped = max(1, min(limit, 100))
        with self.db.connect() as conn:
            dump_rows = conn.execute(
                """
                SELECT id, raw_text, source, status, summary, triage_json, vault_path, created_at
                FROM brain_dumps
                ORDER BY created_at DESC, rowid DESC
                LIMIT ?
                """,
                (capped,),
            ).fetchall()

            results: list[BrainDumpOut] = []
            for row in dump_rows:
                dump_id = str(row["id"])
                try:
                    triage = json.loads(str(row["triage_json"]))
                except json.JSONDecodeError:
                    triage = {}
                if not isinstance(triage, dict):
                    triage = {}

                suggestions: list[TriagedTaskSuggestion] = []
                raw_sugs = triage.get("suggestions", [])
                if isinstance(raw_sugs, list):
                    for item in raw_sugs:
                        if isinstance(item, dict):
                            try:
                                suggestions.append(TriagedTaskSuggestion.model_validate(item))
                            except Exception:
                                continue

                task_rows = conn.execute(
                    """
                    SELECT id, title, notes, status, is_top3, is_quick_win,
                           est_minutes, buffer_minutes, first_step, due_at,
                           source_dump_id, vault_path, created_at, updated_at, completed_at
                    FROM tasks
                    WHERE source_dump_id = ?
                    ORDER BY created_at ASC, rowid ASC
                    """,
                    (dump_id,),
                ).fetchall()
                created_tasks = [_row_to_task_out(t) for t in task_rows]

                results.append(
                    BrainDumpOut(
                        id=dump_id,
                        raw_text=str(row["raw_text"]),
                        source=str(row["source"]),
                        status=str(row["status"]),
                        summary=str(row["summary"]),
                        provider_used=str(triage.get("provider_used", "heuristic")),
                        quick_win_step=str(triage.get("quick_win_step", "")),
                        suggestions=suggestions,
                        created_tasks=created_tasks,
                        vault_path=row["vault_path"],
                        created_at=str(row["created_at"]),
                    )
                )
        return results
