"""Settings, read from backend/.env and the process environment."""

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BACKEND_DIR.parent / "data"


@dataclass(frozen=True)
class Settings:
    docs_dir: Path = DATA_DIR / "docs"
    index_path: Path = DATA_DIR / "index.sqlite"
    model: str = "claude-haiku-5-5"
    effort: str = "medium"
    fallbacks: str = ""
    top_k: int = 60


def load_settings() -> Settings:
    load_dotenv(BACKEND_DIR / ".env")
    # The SDK treats an empty key as a real one, which hides other credentials.
    if not os.environ.get("ANTHROPIC_API_KEY", "x").strip():
        del os.environ["ANTHROPIC_API_KEY"]
    env = os.environ
    return Settings(
        docs_dir=Path(env.get("DOCS_DIR") or Settings.docs_dir).resolve(),
        index_path=Path(env.get("INDEX_PATH") or Settings.index_path).resolve(),
        model=env.get("LLM_MODEL") or Settings.model,
        effort=env.get("LLM_EFFORT", Settings.effort).strip(),
        fallbacks=env.get("LLM_FALLBACKS", Settings.fallbacks).strip(),
        top_k=int(env.get("RETRIEVAL_TOP_K") or Settings.top_k),
    )
