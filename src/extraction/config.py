"""Configuration loader for Phase 2 extraction and Chandra API."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


def load_dotenv_file(env_path: Path = Path(".env")) -> None:
    """Load key=value pairs from a local .env file without overriding existing env vars."""
    if not env_path.exists() or not env_path.is_file():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = val


@dataclass(frozen=True)
class ChandraConfig:
    """Runtime configuration for Datalab Chandra hosted API."""

    ocr_provider: str
    api_key: str
    api_url: str
    ocr_mode: str
    table_mode: str
    chart_mode: str
    max_concurrent_requests: int
    request_timeout_seconds: float = 60.0
    poll_interval_seconds: float = 1.5
    max_poll_seconds: float = 300.0
    max_retries: int = 3

    @classmethod
    def from_env(cls, env_path: Path = Path(".env")) -> "ChandraConfig":
        """Build configuration from environment variables (and optional .env file)."""
        load_dotenv_file(env_path)
        if not os.getenv("DATALAB_API_KEY") and env_path == Path(".env"):
            load_dotenv_file(Path("../.env"))
        concurrency = max(1, min(8, int(os.getenv("CHANDRA_MAX_CONCURRENT_REQUESTS", "2"))))
        return cls(
            ocr_provider=os.getenv("OCR_PROVIDER", "chandra").strip().lower(),
            api_key=os.getenv("DATALAB_API_KEY", "").strip(),
            api_url=os.getenv("CHANDRA_API_URL", "https://www.datalab.to/api/v1/convert").strip(),
            ocr_mode=os.getenv("CHANDRA_OCR_MODE", "balanced").strip().lower(),
            table_mode=os.getenv("CHANDRA_TABLE_MODE", "accurate").strip().lower(),
            chart_mode=os.getenv("CHANDRA_CHART_MODE", "accurate").strip().lower(),
            max_concurrent_requests=concurrency,
        )
