from functools import lru_cache

from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "CampusPulse API"
    app_env: Literal["development", "production"] = "development"
    api_prefix: str = ""
    cors_origins: list[str] = [
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:5174",
        "http://127.0.0.1:5174",
    ]
    cors_origin_regex: str | None = None
    log_level: str = "INFO"
    use_mock_services: bool = False
    weather_latitude: float = Field(default=12.9716, ge=-90, le=90)
    weather_longitude: float = Field(default=77.5946, ge=-180, le=180)
    weather_location: str = "Bengaluru, IN"
    weather_timeout_seconds: float = Field(default=10.0, gt=0, le=60)
    weather_cache_ttl_seconds: int = Field(default=21600, ge=0, le=604800)
    electricity_tariff_inr_per_kwh: float | None = Field(default=None, ge=0, allow_inf_nan=False)
    grid_emission_factor_kg_per_kwh: float | None = Field(default=None, ge=0, allow_inf_nan=False)
    optimization_max_runtime_seconds: float = Field(default=5.0, gt=0, le=30)
    deepseek_api_key: str | None = Field(default=None, repr=False)
    deepseek_base_url: str = "https://api.deepseek.com"
    deepseek_model: str = "deepseek-chat"
    deepseek_timeout_seconds: float = Field(default=8.0, gt=0, le=60)
    vtu_portal_password: str = Field(default="cmrit@123", repr=False)
    vtu_storage_dir: str | None = None
    serve_static: bool = False
    static_main_dir: str | None = None
    static_vtu_dir: str | None = None

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    @field_validator("deepseek_api_key")
    @classmethod
    def normalize_deepseek_key(cls, value: str | None) -> str | None:
        if isinstance(value, str):
            stripped = value.strip()
            return stripped or None
        return None

    @field_validator("api_prefix")
    @classmethod
    def normalize_prefix(cls, value: str) -> str:
        if not value or value == "/":
            return ""
        return "/" + value.strip("/")


@lru_cache
def get_settings() -> Settings:
    return Settings()
