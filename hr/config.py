"""Settings from the environment or .env. Nothing secret is committed."""
from __future__ import annotations

from datetime import date
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # data
    data_backend: str = "local"                 # local (data/*.csv) | databricks
    databricks_host: str = ""
    databricks_http_path: str = ""
    databricks_token: str = ""
    databricks_catalog: str = "workspace"
    databricks_schema: str = "hr"
    hr_as_of: date = date(2026, 12, 15)         # the generated data is dated 15 Dec 2026
    audit_db: str = "data/audit.db"

    # sign-in
    auth_mode: str = "off"                      # off | entra
    entra_tenant_id: str = ""
    entra_api_client_id: str = ""
    demo_user: str = "danishe7@mohitdel7outlook.onmicrosoft.com"   # who you are when AUTH_MODE=off
    # real sign-in email -> demo employee email, e.g. "you@outlook.com=hr.director@example.com".
    # Set it in .env or the Container App, so real addresses never go into the repo.
    email_aliases: str = ""
    # MCP server: most tool calls one signed-in user may make in 60 seconds (0 = no limit)
    mcp_rate_limit_per_minute: int = 30


@lru_cache
def get_settings() -> Settings:
    return Settings()
