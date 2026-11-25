from dataclasses import dataclass, field
from pathlib import Path
import os
import secrets

ROOT = Path(os.getenv("LABOPS_ROOT", str(Path(__file__).resolve().parents[2]))).resolve()


@dataclass
class Settings:
    database_url: str = field(default_factory=lambda: os.getenv("LABOPS_DATABASE_URL", "sqlite:///var/labops.db"))
    environment: str = field(default_factory=lambda: os.getenv("LABOPS_ENV", "development"))
    ai_mode: str = field(default_factory=lambda: os.getenv("LABOPS_AI_MODE", "offline"))
    routing: str = field(default_factory=lambda: os.getenv("LABOPS_MODEL_ROUTING", "dynamic"))
    auth_secret: str = field(default_factory=lambda: os.getenv("LABOPS_AUTH_SECRET", ""))
    fast_model: str = field(default_factory=lambda: os.getenv("LABOPS_FAST_MODEL", "gemini-3.1-flash-lite"))
    reasoning_model: str = field(default_factory=lambda: os.getenv("LABOPS_REASONING_MODEL", "gemini-3.5-flash-lite"))
    embedding_model: str = field(default_factory=lambda: os.getenv("LABOPS_EMBEDDING_MODEL", "gemini-embedding-001"))
    local_embedding_model: str = "BAAI/bge-base-en-v1.5"
    local_embedding_cache: Path = field(default_factory=lambda: ROOT / "var" / "embedding-models")
    seed_demo: bool = field(default_factory=lambda: os.getenv("LABOPS_SEED_DEMO", "true").lower() == "true")
    var_dir: Path = field(default_factory=lambda: ROOT / "var")

    def __post_init__(self):
        self.var_dir.mkdir(exist_ok=True, parents=True)
        if self.environment == "production":
            if len(self.auth_secret) < 32 or "replace-with" in self.auth_secret:
                raise ValueError("Production requires a random LABOPS_AUTH_SECRET of at least 32 characters")
            if self.seed_demo:
                raise ValueError("Set LABOPS_SEED_DEMO=false in production")
            if self.database_url.startswith("sqlite"):
                raise ValueError("Production requires persistent PostgreSQL, not container-local SQLite")
        if not self.auth_secret:
            secret_file = self.var_dir / "development-auth-secret"
            if not secret_file.exists():
                secret_file.write_text(secrets.token_urlsafe(48), encoding="utf-8")
            self.auth_secret = secret_file.read_text(encoding="utf-8").strip()
        if self.ai_mode not in {"offline", "gemini", "groq"}:
            raise ValueError("LABOPS_AI_MODE must be offline, gemini, or groq")
        if self.ai_mode == "groq":
            # A stale Gemini model in .env must never trigger a Google call.
            if self.fast_model.startswith("gemini"):
                self.fast_model = "openai/gpt-oss-20b"
            if self.reasoning_model.startswith("gemini"):
                self.reasoning_model = "openai/gpt-oss-120b"
