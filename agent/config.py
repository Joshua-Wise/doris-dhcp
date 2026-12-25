import json
import os
import sys
from pathlib import Path
from typing import Annotated

from pydantic import field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


def _config_dir() -> Path:
    """Directory holding .env and any relative data paths.

    A Windows service starts with its CWD in System32, so the frozen
    (PyInstaller) build anchors config to %ProgramData%\\Doris instead
    of the working directory. DORIS_CONFIG_DIR overrides everything.
    """
    override = os.environ.get("DORIS_CONFIG_DIR")
    if override:
        return Path(override)
    if getattr(sys, "frozen", False) and sys.platform == "win32":
        program_data = os.environ.get("ProgramData", r"C:\ProgramData")
        return Path(program_data) / "Doris"
    return Path.cwd()


CONFIG_DIR = _config_dir()


def _parse_str_list(value: object) -> object:
    """Accept either a JSON list or a plain comma-separated string.

    NoDecode on the field skips pydantic-settings' own JSON decoding,
    which would otherwise crash the agent on a hand-edited value with a
    typo before this code could produce a readable error.
    """
    if not isinstance(value, str):
        return value
    text = value.strip()
    if not text:
        return []
    if text.startswith("["):
        try:
            return json.loads(text)
        except json.JSONDecodeError as exc:
            raise ValueError(
                f'not valid JSON ({exc}). Use e.g. ["a","b"] with straight '
                f"double quotes, or plain comma-separated values: a,b"
            ) from exc
    return [item.strip() for item in text.split(",") if item.strip()]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(CONFIG_DIR / ".env"),
        # utf-8-sig tolerates the BOM that Notepad adds when editing .env
        env_file_encoding="utf-8-sig",
        env_prefix="DORIS_",
    )

    host: str = "0.0.0.0"
    port: int = 8080
    server_name: str = ""
    api_key: str = ""
    # Second X-API-Key that may only read (GET/HEAD/OPTIONS, no /users)
    readonly_api_key: str = ""
    google_client_id: str = ""
    google_client_secret: str = ""
    # Google Workspace domain accounts must belong to; empty = any
    allowed_domain: str = ""
    # Signs the UI's session tokens; empty = random per process, so
    # sessions end on restart
    session_secret: str = ""
    session_hours: float = 12
    allowed_emails: Annotated[list[str], NoDecode] = []
    cors_origins: Annotated[list[str], NoDecode] = ["*"]
    health_cache_seconds: int = 30
    powershell_path: str = "powershell.exe"
    powershell_timeout: int = 60
    cache_db_path: str = "doris_cache.db"
    # Full syncs are reconciliation now that the audit-log tailer applies
    # lease changes incrementally; the fallback interval takes over when
    # the tailer is disabled or erroring.
    sync_interval_minutes: int = 360
    sync_fallback_interval_minutes: int = 30
    sync_on_startup: bool = True
    sync_concurrency: int = 2
    audit_tail_enabled: bool = True
    # Explicit audit log directory or file override; empty = discover via
    # Get-DhcpServerAuditLog. Also how the fake/replay dev mode points the
    # tailer at a local directory.
    audit_log_path: str = ""
    audit_log_poll_seconds: float = 3.0
    # Opt-in: run Set-DhcpServerAuditLog -Enable $true when audit logging
    # is off. Off by default — the agent shouldn't mutate DHCP server
    # config unless asked.
    audit_log_autoenable: bool = False
    event_batch_seconds: float = 2.0
    event_batch_max_ips: int = 50
    stats_refresh_minutes: int = 5
    alert_warning_threshold: int = 75
    alert_critical_threshold: int = 90
    snapshot_interval_minutes: int = 30
    snapshot_retention_days: int = 30
    device_history_retention_days: int = 180
    # Public address of the UI. Google sends people back to
    # <portal_url>/auth/google/callback after sign-in.
    portal_url: str = ""

    _parse_lists = field_validator("allowed_emails", "cors_origins", mode="before")(
        _parse_str_list
    )


try:
    settings = Settings()
except Exception as exc:
    # A typo in a hand-edited .env lands here; a clear message beats the
    # raw traceback the service log would otherwise fill up with.
    sys.stderr.write(
        f"Doris agent: invalid configuration "
        f"(check {CONFIG_DIR / '.env'}): {exc}\n"
    )
    raise SystemExit(1) from exc

if not Path(settings.cache_db_path).is_absolute():
    settings.cache_db_path = str(CONFIG_DIR / settings.cache_db_path)
