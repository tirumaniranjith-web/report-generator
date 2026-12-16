"""SQLAlchemy database layer (SQLite default, PostgreSQL-ready)."""

from datetime import datetime, timezone
import json
from typing import Any, Generator

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    create_engine,
)
from sqlalchemy.orm import declarative_base, relationship, sessionmaker, Session

from .config import settings


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


connect_args = {"check_same_thread": False} if settings.database_url.startswith("sqlite") else {}
engine = create_engine(
    settings.database_url,
    connect_args=connect_args,
    pool_pre_ping=True,
    future=True,
)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine, future=True)
Base = declarative_base()


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(80), unique=True, nullable=False, index=True)
    full_name = Column(String(120), nullable=False)
    role = Column(String(32), nullable=False, default="analyst")  # admin | analyst | reviewer
    password_hash = Column(String(256), nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class ReportTemplate(Base):
    __tablename__ = "report_templates"

    id = Column(Integer, primary_key=True, index=True)
    template_key = Column(String(64), unique=True, nullable=False, index=True)
    display_name = Column(String(160), nullable=False)
    filename = Column(String(160), nullable=False)
    assessment_category = Column(String(64), nullable=False)
    testing_methodology = Column(String(64), nullable=False)
    version = Column(String(32), nullable=False, default="1.0.0")
    file_path = Column(String(512), nullable=False)
    file_hash = Column(String(128), nullable=False, default="")
    is_available = Column(Boolean, default=True, nullable=False)
    is_custom = Column(Boolean, default=False, nullable=False)
    uploaded_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    versions = relationship("TemplateVersion", back_populates="template", cascade="all, delete-orphan")


class TemplateVersion(Base):
    __tablename__ = "template_versions"

    id = Column(Integer, primary_key=True, index=True)
    template_id = Column(Integer, ForeignKey("report_templates.id"), nullable=False)
    version = Column(String(32), nullable=False)
    file_path = Column(String(512), nullable=False)
    file_hash = Column(String(128), nullable=False)
    uploaded_by = Column(String(80), nullable=False, default="system")
    notes = Column(String(256), nullable=False, default="")
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    template = relationship("ReportTemplate", back_populates="versions")


class VulnerabilityKBItem(Base):
    __tablename__ = "vulnerability_kb"

    id = Column(Integer, primary_key=True, index=True)
    slug = Column(String(128), unique=True, nullable=False, index=True)
    title = Column(String(256), nullable=False, index=True)
    category_scope = Column(String(32), nullable=False, default="All")  # Web | Mobile | API | All
    default_severity = Column(String(32), nullable=False, default="Medium")
    cve_cwe = Column(String(64), nullable=False, default="CWE-200")
    owasp_web_code = Column(String(64), nullable=False, default="")
    owasp_mobile_code = Column(String(64), nullable=False, default="")
    owasp_api_code = Column(String(64), nullable=False, default="")
    description = Column(Text, nullable=False, default="")
    observation_template = Column(Text, nullable=False, default="")
    impact = Column(Text, nullable=False, default="")
    recommendation = Column(Text, nullable=False, default="")
    references_json = Column(Text, nullable=False, default="[]")
    keywords_json = Column(Text, nullable=False, default="[]")
    is_custom = Column(Boolean, default=False, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class ReportRecord(Base):
    __tablename__ = "reports"

    id = Column(Integer, primary_key=True, index=True)
    report_code = Column(String(64), unique=True, nullable=False, index=True)
    customer_name = Column(String(200), nullable=False)
    application_name = Column(String(200), nullable=False)
    application_url = Column(String(512), nullable=False, default="")
    assessment_category = Column(String(64), nullable=False)
    testing_methodology = Column(String(64), nullable=False)
    assessment_start_date = Column(String(32), nullable=False, default="")
    assessment_end_date = Column(String(32), nullable=False, default="")
    report_date = Column(String(32), nullable=False, default="")
    report_version = Column(String(32), nullable=False, default="1.0")
    prepared_by = Column(String(160), nullable=False, default="Security Assessment Team")
    reviewed_by = Column(String(160), nullable=False, default="")
    template_key = Column(String(64), nullable=False)
    template_version = Column(String(32), nullable=False, default="1.0.0")
    status = Column(String(32), nullable=False, default="draft")  # draft | approved | generated
    findings_json = Column(Text, nullable=False, default="[]")
    owasp_summary_json = Column(Text, nullable=False, default="[]")
    severity_stats_json = Column(Text, nullable=False, default="{}")
    qa_result_json = Column(Text, nullable=False, default="{}")
    docx_filename = Column(String(256), nullable=False, default="")
    docx_path = Column(String(512), nullable=False, default="")
    pdf_path = Column(String(512), nullable=False, default="")
    summary_xlsx_path = Column(String(512), nullable=False, default="")
    owasp_xlsx_path = Column(String(512), nullable=False, default="")
    created_by = Column(String(80), nullable=False, default="admin")
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(80), nullable=False, default="anonymous")
    action = Column(String(120), nullable=False)
    resource_type = Column(String(64), nullable=False, default="")
    resource_id = Column(String(128), nullable=False, default="")
    details = Column(Text, nullable=False, default="")
    ip_address = Column(String(64), nullable=False, default="")
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class AppSetting(Base):
    __tablename__ = "app_settings"

    key = Column(String(128), primary_key=True)
    value_json = Column(Text, nullable=False, default="{}")
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def dumps_json(data: Any) -> str:
    return json.dumps(data, ensure_ascii=False)


def loads_json(raw: str, default: Any) -> Any:
    try:
        return json.loads(raw) if raw else default
    except Exception:
        return default
