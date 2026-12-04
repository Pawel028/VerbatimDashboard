"""Runtime settings, read from the environment (and a local .env in development)."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from voc.security.secrets import load_dotenv

ROOT = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class Settings:
    database_url: str = "sqlite:///data/voc.db"
    default_tenant: str = "demo"
    llm_model: str = "claude-opus-5-5"
    dimensions_dir: Path = field(default_factory=lambda: Path(os.getenv("VOC_CONFIG_DIR", ROOT / "config")) / "dimensions")

    @property
    def llm_enabled(self) -> bool:
        return bool(os.getenv("ANTHROPIC_API_KEY") or os.getenv("ANTHROPIC_AUTH_TOKEN"))


def normalize_database_url(url: str) -> str:
    """Hosting providers (Render, Heroku) hand out postgres:// or postgresql:// URLs.
    SQLAlchemy needs the driver named, so point them at psycopg 3."""
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url.removeprefix(prefix)
    return url


def get_settings() -> Settings:
    load_dotenv()
    url = normalize_database_url(os.getenv("DATABASE_URL", "sqlite:///data/voc.db"))
    if url.startswith("sqlite:///") and not url.startswith("sqlite:////"):
        # Relative SQLite paths are resolved from the repository root.
        path = ROOT / url.removeprefix("sqlite:///")
        path.parent.mkdir(parents=True, exist_ok=True)
        url = f"sqlite:///{path}"
    return Settings(
        database_url=url,
        default_tenant=os.getenv("VOC_DEFAULT_TENANT", "demo"),
        llm_model=os.getenv("VOC_LLM_MODEL", "claude-opus-5-5"),
    )
