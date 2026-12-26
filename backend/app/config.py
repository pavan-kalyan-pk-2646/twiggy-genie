"""Environment-based configuration. Nothing secret has a usable default."""
from __future__ import annotations

from decimal import Decimal
from functools import lru_cache

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    environment: str = "development"
    database_url: str = "postgresql+psycopg://twiggy:twiggy@localhost:5432/twiggy"
    log_level: str = "INFO"

    # Browser origins allowed to call the API (comma separated).
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    # Host headers accepted by the MCP endpoint (DNS-rebinding protection). "*" disables the check,
    # which is only appropriate behind a proxy that already validates Host.
    mcp_allowed_hosts: str = "localhost:*,127.0.0.1:*,testserver"
    public_base_url: str = "http://localhost:8000"
    # Folder of the built website (frontend/dist), to serve it from this process. Empty: something else serves it.
    web_dir: str = ""
    # Number of trusted reverse proxies in front of the app (used to read X-Forwarded-For safely).
    trusted_proxy_count: int = 0

    token_ttl_hours: int = 24 * 7
    eval_token_ttl_hours: int = 24
    eval_token_enabled: bool = True
    auth_rate_limit_per_minute: int = 20
    eval_rate_limit_per_minute: int = 60
    agent_rate_limit_per_minute: int = 30

    # auto: the official dataset once it is imported, otherwise whatever is there. Or name one source: official, dev_seed, all.
    catalogue_source: str = "auto"
    # Labelled demo kitchens (burgers, drinks, combos) next to the official ones. Evaluator accounts never see them.
    show_demo_menu: bool = True
    # The dataset's is_open flag always decides. Turn this on to also refuse orders outside the published hours.
    enforce_opening_hours: bool = False

    confirmation_ttl_seconds: int = 600
    high_value_threshold: Decimal = Decimal("2000")
    # Simulated minutes that pass per real minute. 20 => a 40 minute order completes in 2 minutes.
    simulation_speed: float = 20.0
    simulator_interval_seconds: float = 2.0

    # Who may see server activity on the evaluation page (comma separated). Empty: any signed-in user. It holds no customer data either way.
    admin_emails: str = ""

    # offline | openai_compatible | anthropic
    llm_provider: str = "offline"
    llm_model: str = ""
    llm_api_key: str = ""
    llm_base_url: str = ""
    llm_timeout_seconds: float = 60
    llm_max_tool_rounds: int = 12
    # A short rate limit is waited out. A longer one, or a model that is down, is answered by the built-in planner, and the chat says so.
    llm_max_wait_seconds: float = 15
    llm_fallback: bool = True
    # Another model at the same address, asked when the first is over its limit. Groq counts each model's limit separately.
    llm_backup_model: str = ""
    llm_price_input_per_million: float | None = None
    llm_price_output_per_million: float | None = None

    @field_validator("database_url")
    @classmethod
    def _driver(cls, v: str) -> str:
        for prefix in ("postgres://", "postgresql://"):
            if v.startswith(prefix):
                return "postgresql+psycopg://" + v[len(prefix):]
        return v

    @field_validator("llm_price_input_per_million", "llm_price_output_per_million", mode="before")
    @classmethod
    def _blank_is_none(cls, v):
        return None if v == "" else v

    @property
    def cors_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def mcp_hosts_list(self) -> list[str]:
        return [o.strip() for o in self.mcp_allowed_hosts.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
