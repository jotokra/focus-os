"""Application configuration loaded via Pydantic Settings."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    """Runtime configuration for Focus OS backend and MCP server."""

    model_config = SettingsConfigDict(
        env_prefix="FOCUS_",
        env_file=str(REPO_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    host: str = "127.0.0.1"
    port: int = 7892
    db_path: Path = Field(default_factory=lambda: REPO_ROOT / "data" / "focus_os.db")
    vault_path: Path = Field(default_factory=lambda: Path.home() / "Vault")
    static_dir: Path = Field(default_factory=lambda: REPO_ROOT / "frontend" / "build" / "web")

    llm_provider: Literal["auto", "anthropic_proxy", "gemini", "heuristic"] = "auto"
    llm_proxy_url: str = "http://127.0.0.1:8080/anthropic/v1/messages"
    llm_model: str = "glm-5.2:cloud"
    gemini_model: str = "gemini-2.5-flash"
    gemini_api_key: str | None = None
    llm_timeout_seconds: float = 15.0

    calendar_ics_url: str | None = None
    n8n_base_url: str = "http://127.0.0.1:5678"
    n8n_webhook_secret: str | None = None

    # Phase 2: Built-in agentic scheduler, optional push notifications & IMAP email pull
    scheduler_enabled: bool = True
    scheduler_poll_seconds: float = 30.0
    ntfy_url: str | None = None
    ntfy_token: str | None = None
    telegram_bot_token: str | None = None
    telegram_chat_id: str | None = None
    imap_host: str | None = None
    imap_port: int = 993
    imap_user: str | None = None
    imap_password: str | None = None

    # Phase 3: Documents Photo Drop-Zone (B&W OCR PDF + Scary-Letter Triage)
    documents_output_dir: Path = Field(default_factory=lambda: REPO_ROOT / "data" / "documents")
    documents_inbox_dir: Path = Field(
        default_factory=lambda: REPO_ROOT / "data" / "inbox_documents"
    )
    photos_documents_album: str = "Inbox-Documents"
    documents_burst_seconds: int = 120
    documents_auto_approve_threshold: float = 0.80

    # Phase 4: eBay / Resale Photo Drop-Zone (Deterministic Polish + A4 Publish)
    ebay_output_dir: Path = Field(default_factory=lambda: REPO_ROOT / "data" / "ebay")
    ebay_inbox_dir: Path = Field(default_factory=lambda: REPO_ROOT / "data" / "inbox_ebay")
    photos_ebay_album: str = "Inbox-eBay"
    ebay_burst_seconds: int = 180
    ebay_marketplace: str = "EBAY_DE"
    ebay_sandbox: bool = True
    ebay_access_token: str | None = None
    ebay_merchant_location_key: str = "default"
    ebay_fulfillment_policy_id: str | None = None
    ebay_payment_policy_id: str | None = None
    ebay_return_policy_id: str | None = None

    cors_origins: list[str] = Field(
        default_factory=lambda: [
            "http://127.0.0.1:7892",
            "http://localhost:7892",
            "http://localhost:8080",
        ]
    )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached runtime settings."""
    return Settings()


def clear_settings_cache() -> None:
    """Reset cached settings (used in tests when env vars change)."""
    get_settings.cache_clear()
