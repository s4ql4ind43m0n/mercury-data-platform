"""Environment-driven settings for Mercury Analytics.

Values come from environment variables, optionally loaded from a local `.env`
file (see `.env.example`). Paths are resolved against the project root.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DUCKDB_PATH = "data/processed/mercury.duckdb"
DEFAULT_SEED = 42


@dataclass(frozen=True)
class Settings:
    environment: str
    duckdb_path: Path
    seed: int


def _load_dotenv() -> None:
    env_file = PROJECT_ROOT / ".env"
    if not env_file.exists():
        return
    try:
        from dotenv import load_dotenv
    except ImportError:  # python-dotenv is optional at runtime
        return
    load_dotenv(env_file, override=False)


def get_settings() -> Settings:
    _load_dotenv()
    duckdb_path = Path(os.getenv("MERCURY_DUCKDB_PATH", DEFAULT_DUCKDB_PATH))
    if not duckdb_path.is_absolute():
        duckdb_path = PROJECT_ROOT / duckdb_path
    return Settings(
        environment=os.getenv("MERCURY_ENV", "local"),
        duckdb_path=duckdb_path,
        seed=int(os.getenv("MERCURY_SEED", str(DEFAULT_SEED))),
    )
