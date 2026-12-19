"""Environment-driven configuration.

Binding rule 2: component location is environment configuration, not code.
The same process serves E1/E2/E3 depending on these settings; model servers
are reached through an OpenAI-compatible contract, so vLLM and Ollama are
interchangeable without code changes.
"""

from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    edition: Literal["e1-web", "e2-office", "e3-offline"] = "e1-web"
    database_url: str = "postgresql+psycopg://jurista:jurista@localhost:5432/jurista"
    model_base_url: str = "http://localhost:8000/v1"
    model_name: str = "unset"
    # Decision log (ARCHITECTURE.md): summary attribution is off by default;
    # enabling it is a per-turn request, never a global default.
    allow_summary_attribution: bool = False
    cors_origins: list[str] = ["http://localhost:3000"]
