"""Pydantic schemas for VAPT Report Generator - CERT-In Edition."""

from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field


SeverityLevel = Literal["Critical", "High", "Medium", "Low", "Informational"]
AssessmentCategory = Literal[
    "Web Application Security Testing",
    "Mobile Application Security Testing",
    "API Security Testing",
]
TestingMethodology = Literal["Black Box", "Grey Box"]
OwaspStatus = Literal[
    "Unsafe / Vulnerable",
    "Safe / No Vulnerability Identified",
    "Not Tested",
    "Inconclusive",
    "Not Applicable",
]


class LoginRequest(BaseModel):
    username: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    username: str
    full_name: str
    role: str


class UserCreateRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=64)
    full_name: str = Field(..., min_length=2, max_length=120)
    role: Literal["admin", "analyst", "reviewer"] = "analyst"
    password: str = Field(..., min_length=6, max_length=128)


class ScreenshotEvidence(BaseModel):
    image_id: str
    filename: str
    content_type: str = "image/png"
    width: int = 0
    height: int = 0
    size_bytes: int = 0
    context_hint: str = ""
    caption: str = ""
    data_base64: str = ""  # base64-encoded original image bytes for lossless preservation & preview


class OwaspMappingItem(BaseModel):
    code: str
    name: str
    standard: str
    edition: str
    confidence: float = 0.0
    is_ambiguous: bool = False
    rationale: str = ""


class FindingItem(BaseModel):
    finding_id: str
    serial_number: int = 1
    original_order: int = 1
    title: str
    severity: Optional[SeverityLevel] = None
    affected_asset: str = ""
    cve_cwe: str = ""
    description: str = ""
    observation: str = ""
    impact: str = ""
    recommendation: str = ""
    references: List[str] = Field(default_factory=list)
    new_or_repeat: str = "New"
    owasp_mappings: List[OwaspMappingItem] = Field(default_factory=list)
    screenshots: List[ScreenshotEvidence] = Field(default_factory=list)
    source_doc: str = ""
    review_status: Literal["Needs Review", "Reviewed", "Approved"] = "Needs Review"
    review_flags: List[str] = Field(default_factory=list)
    is_duplicate: bool = False
    ai_assisted: bool = False
    bookmark_name: str = ""


class OwaspCategorySummary(BaseModel):
    number: int
    code: str
    name: str
    standard: str
    edition: str
    status: OwaspStatus = "Not Tested"
    mapped_finding_ids: List[str] = Field(default_factory=list)
    justification: str = ""


class SeverityStats(BaseModel):
    Critical: int = 0
    High: int = 0
    Medium: int = 0
    Low: int = 0
    Informational: int = 0
    total: int = 0
    percentages: Dict[str, float] = Field(default_factory=dict)
    overall_risk: str = "Informational"


class ReportMetadataInput(BaseModel):
    customer_name: str = Field(..., min_length=1, max_length=200)
    application_name: str = Field(..., min_length=1, max_length=200)
    application_url: str = ""
    assessment_category: AssessmentCategory
    testing_methodology: TestingMethodology
    assessment_start_date: str = ""
    assessment_end_date: str = ""
    report_date: str = ""
    report_version: str = "1.0"
    prepared_by: str = "Security Assessment Team"
    reviewed_by: str = ""
    testing_environment: str = "Production"
    asset_criticality: str = "HIGH"
    audit_report_type: str = "First Audit Report"
    scope_notes: str = "No data was changed, modified, deleted, or altered during the testing activity."
    use_ai_assistance: bool = False
    owasp_edition: Optional[str] = None


class AnalyzePocResponse(BaseModel):
    findings: List[FindingItem]
    severity_stats: SeverityStats
    owasp_summary: List[OwaspCategorySummary]
    extracted_metadata: Dict[str, str] = Field(default_factory=dict)
    warnings: List[str] = Field(default_factory=list)
    template_status: Dict[str, Any] = Field(default_factory=dict)


class RecalculateRequest(BaseModel):
    assessment_category: AssessmentCategory
    testing_methodology: TestingMethodology
    findings: List[FindingItem]
    owasp_summary: Optional[List[OwaspCategorySummary]] = None
    owasp_edition: Optional[str] = None
    preserve_manual_order: bool = False


class GenerateReportRequest(BaseModel):
    metadata: ReportMetadataInput
    findings: List[FindingItem]
    owasp_summary: List[OwaspCategorySummary]
    approved: bool = False


class QACheckItem(BaseModel):
    check_name: str
    category: str
    passed: bool
    severity: Literal["critical", "warning", "info"] = "critical"
    message: str


class QAResult(BaseModel):
    passed: bool
    readiness_score: int
    critical_failures: int
    warnings_count: int
    checks: List[QACheckItem] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)


class VulnerabilityKBInput(BaseModel):
    title: str
    category_scope: Literal["Web", "Mobile", "API", "All"] = "All"
    default_severity: SeverityLevel = "Medium"
    cve_cwe: str = "CWE-200"
    owasp_web_code: str = ""
    owasp_mobile_code: str = ""
    owasp_api_code: str = ""
    description: str
    observation_template: str = ""
    impact: str
    recommendation: str
    references: List[str] = Field(default_factory=list)
    keywords: List[str] = Field(default_factory=list)


class CompareReportsRequest(BaseModel):
    baseline_report_id: int
    current_report_id: int
