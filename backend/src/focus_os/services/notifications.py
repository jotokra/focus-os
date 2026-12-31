"""Optional outbound push notifications via ntfy and Telegram Bot API."""

from __future__ import annotations

import httpx

from focus_os.config import Settings
from focus_os.models import NotifyResultOut

_NTFY_PRIORITY_MAP: dict[str, str] = {
    "min": "1",
    "low": "2",
    "default": "3",
    "high": "4",
    "urgent": "5",
    "max": "5",
    "1": "1",
    "2": "2",
    "3": "3",
    "4": "4",
    "5": "5",
}


def _safe_header_value(value: str) -> str:
    """Keep HTTP header values latin-1 safe so emoji titles never crash dispatch."""
    cleaned = value.replace("\r", " ").replace("\n", " ").strip()
    return cleaned.encode("latin-1", errors="ignore").decode("latin-1").strip() or "Focus OS"


class NotificationService:
    """Best-effort push notifier supporting ntfy and Telegram without failing callers."""

    def __init__(
        self,
        settings: Settings,
        *,
        timeout_seconds: float = 10.0,
        http_client: httpx.Client | None = None,
    ) -> None:
        self.settings = settings
        self.timeout_seconds = timeout_seconds
        self._http_client = http_client

    def _post(
        self,
        url: str,
        *,
        headers: dict[str, str] | None = None,
        content: bytes | None = None,
        json_body: dict[str, object] | None = None,
    ) -> httpx.Response:
        if self._http_client is not None:
            return self._http_client.post(
                url,
                headers=headers,
                content=content,
                json=json_body,
                timeout=self.timeout_seconds,
            )
        return httpx.post(
            url,
            headers=headers,
            content=content,
            json=json_body,
            timeout=self.timeout_seconds,
        )

    def send(
        self,
        title: str,
        body: str,
        priority: str = "default",
        *,
        tags: str = "focus-os",
    ) -> NotifyResultOut:
        """Send a notification to all configured channels; never raises on error."""
        channels: list[str] = []
        errors: list[str] = []

        ntfy_url = (self.settings.ntfy_url or "").strip()
        if ntfy_url:
            try:
                ntfy_priority = _NTFY_PRIORITY_MAP.get(priority.lower(), "3")
                headers: dict[str, str] = {
                    "Title": _safe_header_value(title),
                    "Tags": _safe_header_value(tags),
                    "Priority": ntfy_priority,
                }
                ntfy_token = (self.settings.ntfy_token or "").strip()
                if ntfy_token:
                    headers["Authorization"] = f"Bearer {ntfy_token}"
                response = self._post(
                    ntfy_url,
                    headers=headers,
                    content=body.encode("utf-8"),
                )
                response.raise_for_status()
                channels.append("ntfy")
            except Exception as exc:
                errors.append(f"ntfy: {exc}")

        bot_token = (self.settings.telegram_bot_token or "").strip()
        chat_id = (self.settings.telegram_chat_id or "").strip()
        if bot_token and chat_id:
            try:
                telegram_url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
                text = f"{title}\n\n{body}".strip() if title.strip() else body.strip()
                response = self._post(
                    telegram_url,
                    json_body={"chat_id": chat_id, "text": text},
                )
                response.raise_for_status()
                channels.append("telegram")
            except Exception as exc:
                errors.append(f"telegram: {exc}")

        return NotifyResultOut(sent=bool(channels), channels=channels, errors=errors)
