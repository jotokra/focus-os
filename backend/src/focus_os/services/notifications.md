# `notifications.py` — Optional Push Nudge Dispatcher

## Purpose
Sends best-effort calm ritual nudges over **ntfy** (`FOCUS_NTFY_URL`, optional `FOCUS_NTFY_TOKEN`) and/or **Telegram Bot API** (`FOCUS_TELEGRAM_BOT_TOKEN` + `FOCUS_TELEGRAM_CHAT_ID`).

## Invariants
- Never raises if unconfigured; returns `NotifyResultOut(sent=False, channels=[], errors=[])`.
- Catches HTTP/network failures per channel and records them in `errors` so calling rituals degrade gracefully.
- Strips non-Latin-1 characters from ntfy HTTP header values so emoji titles never fail header encoding.
