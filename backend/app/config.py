"""Application configuration for VAPT Report Generator - CERT-In Edition."""

from pathlib import Path
from pydantic_settings import BaseSettings


BASE_DIR = Path(__file__).resolve().parent.parent
APP_DIR = Path(__file__).resolve().parent
STORAGE_DIR = BASE_DIR / "storage"
TEMPLATES_DIR = STORAGE_DIR / "templates"
TEMPLATE_VERSIONS_DIR = TEMPLATES_DIR / "versions"
UPLOADS_DIR = STORAGE_DIR / "uploads"
GENERATED_DIR = STORAGE_DIR / "generated"
DATA_DIR = APP_DIR / "data"


class Settings(BaseSettings):
    app_name: str = "VAPT Report Generator – CERT-In Edition"
    app_version: str = "1.0.0"
    database_url: str = f"sqlite:///{(STORAGE_DIR / 'vapt_platform.db').as_posix()}"
    jwt_secret_key: str = "certin-vapt-local-secret-change-in-production-2026"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 720
    max_upload_bytes: int = 50 * 1024 * 1024  # 50 MB per DOCX
    max_zip_uncompressed_bytes: int = 200 * 1024 * 1024  # 200 MB ZIP bomb guard
    max_zip_entries: int = 2000
    max_compression_ratio: float = 100.0
    upload_retention_hours: int = 24
    # Optional AI assistance (disabled by default, requires explicit user authorization)
    ai_enabled: bool = False
    ai_provider: str = "none"
    ai_api_key: str = ""
    ai_model: str = ""
    default_owasp_web_edition: str = "2025"
    default_owasp_mobile_edition: str = "2024"
    default_owasp_api_edition: str = "2023"

    class Config:
        env_prefix = "VAPT_"


settings = Settings()

for d in (STORAGE_DIR, TEMPLATES_DIR, TEMPLATE_VERSIONS_DIR, UPLOADS_DIR, GENERATED_DIR):
    d.mkdir(parents=True, exist_ok=True)
