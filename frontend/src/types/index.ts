export type SeverityLevel = "Critical" | "High" | "Medium" | "Low" | "Informational";

export type AssessmentCategory =
  | "Web Application Security Testing"
  | "Mobile Application Security Testing"
  | "API Security Testing";

export type TestingMethodology = "Black Box" | "Grey Box" | "iOS" | "Android";

export type OwaspStatus =
  | "Unsafe / Vulnerable"
  | "Safe / No Vulnerability Identified"
  | "Not Tested"
  | "Inconclusive"
  | "Not Applicable";

export interface UserSession {
  access_token: string;
  username: string;
  full_name: string;
  role: "admin" | "analyst" | "reviewer" | string;
}

export interface ScreenshotEvidence {
  image_id: string;
  filename: string;
  content_type: string;
  width: number;
  height: number;
  size_bytes: number;
  context_hint: string;
  caption: string;
  data_base64: string;
}

export interface OwaspMappingItem {
  code: string;
  name: string;
  standard: string;
  edition: string;
  confidence: number;
  is_ambiguous: boolean;
  rationale: string;
}

export interface FindingItem {
  finding_id: string;
  serial_number: number;
  original_order: number;
  title: string;
  severity: SeverityLevel | null;
  affected_asset: string;
  cve_cwe: string;
  description: string;
  observation: string;
  impact: string;
  recommendation: string;
  references: string[];
  new_or_repeat: string;
  owasp_mappings: OwaspMappingItem[];
  screenshots: ScreenshotEvidence[];
  source_doc: string;
  review_status: "Needs Review" | "Reviewed" | "Approved";
  review_flags: string[];
  is_duplicate: boolean;
  ai_assisted: boolean;
  bookmark_name: string;
}

export interface OwaspCategorySummary {
  number: number;
  code: string;
  name: string;
  standard: string;
  edition: string;
  status: OwaspStatus;
  mapped_finding_ids: string[];
  justification: string;
}

export interface SeverityStats {
  Critical: number;
  High: number;
  Medium: number;
  Low: number;
  Informational: number;
  total: number;
  percentages: Record<string, number>;
  overall_risk: string;
}

export interface ReportMetadataInput {
  customer_name: string;
  application_name: string;
  application_url: string;
  document_id: string;
  assessment_category: AssessmentCategory;
  testing_methodology: TestingMethodology;
  assessment_start_date: string;
  assessment_end_date: string;
  report_date: string;
  report_version: string;
  prepared_by: string;
  reviewed_by: string;
  testing_environment: string;
  asset_criticality: string;
  audit_report_type: string;
  scope_notes: string;
  use_ai_assistance: boolean;
  owasp_edition?: string;
}

export interface TemplateItem {
  id: number;
  template_key: string;
  display_name: string;
  filename: string;
  assessment_category: AssessmentCategory;
  testing_methodology: TestingMethodology;
  version: string;
  file_hash: string;
  is_available: boolean;
  is_custom: boolean;
  uploaded_at: string;
  updated_at: string;
}

export interface QACheckItem {
  check_name: string;
  category: string;
  passed: boolean;
  severity: "critical" | "warning" | "info";
  message: string;
}

export interface QAResult {
  passed: boolean;
  readiness_score: number;
  critical_failures: number;
  warnings_count: number;
  checks: QACheckItem[];
  warnings: string[];
}

export interface GeneratedReportRecord {
  id: number;
  report_code: string;
  customer_name: string;
  application_name: string;
  application_url: string;
  assessment_category: AssessmentCategory;
  testing_methodology: TestingMethodology;
  report_date: string;
  report_version: string;
  prepared_by: string;
  reviewed_by: string;
  template_key: string;
  template_version: string;
  status: string;
  severity_stats: SeverityStats;
  qa_result: QAResult;
  docx_filename: string;
  has_pdf: boolean;
  has_summary_xlsx: boolean;
  has_owasp_xlsx: boolean;
  created_by: string;
  created_at: string;
}

export interface DashboardStats {
  total_reports: number;
  total_vulnerabilities: number;
  critical_findings: number;
  high_findings: number;
  medium_findings: number;
  low_findings: number;
  informational_findings: number;
  web_reports: number;
  mobile_reports: number;
  api_reports: number;
  blackbox_reports: number;
  greybox_reports: number;
  ios_reports?: number;
  android_reports?: number;
  templates_available: number;
  templates_total: number;
  recent_reports: GeneratedReportRecord[];
  recent_activity: Array<{
    id: number;
    username: string;
    action: string;
    details: string;
    created_at: string;
  }>;
}
