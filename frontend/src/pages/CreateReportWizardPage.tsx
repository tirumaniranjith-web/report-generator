import React, { useEffect, useState } from "react";
import {
  CheckCircle2,
  AlertTriangle,
  UploadCloud,
  FileText,
  Trash2,
  ArrowUp,
  ArrowDown,
  Edit3,
  Plus,
  Download,
  Eye,
  ShieldCheck,
  Sparkles,
  X,
  Image as ImageIcon,
} from "lucide-react";
import { api, downloadProtectedFile } from "../api/client";
import {
  AssessmentCategory,
  FindingItem,
  OwaspCategorySummary,
  OwaspStatus,
  QAResult,
  ReportMetadataInput,
  SeverityLevel,
  SeverityStats,
  TestingMethodology,
} from "../types";
import { SeverityBadge } from "../components/SeverityBadge";

const CATEGORIES: AssessmentCategory[] = [
  "Web Application Security Testing",
  "Mobile Application Security Testing",
  "API Security Testing",
];

const WEB_API_METHODOLOGIES: TestingMethodology[] = ["Black Box", "Grey Box"];
const MOBILE_PLATFORMS: TestingMethodology[] = ["iOS", "Android"];
const SEVERITIES: SeverityLevel[] = ["Critical", "High", "Medium", "Low", "Informational"];
const OWASP_STATUSES: OwaspStatus[] = [
  "Unsafe / Vulnerable",
  "Safe / No Vulnerability Identified",
  "Not Tested",
  "Inconclusive",
  "Not Applicable",
];

export const CreateReportWizardPage: React.FC = () => {
  const today = new Date().toISOString().slice(0, 10);

  const [step, setStep] = useState<number>(1);
  const [meta, setMeta] = useState<ReportMetadataInput>({
    customer_name: "",
    application_name: "",
    application_url: "",
    document_id: "",
    assessment_category: "Web Application Security Testing",
    testing_methodology: "Black Box",
    assessment_start_date: today,
    assessment_end_date: today,
    report_date: today,
    report_version: "1.0",
    prepared_by: "Security Assessment Team",
    reviewed_by: "",
    testing_environment: "Production",
    asset_criticality: "HIGH",
    audit_report_type: "First Audit Report",
    scope_notes: "",
    use_ai_assistance: false,
    owasp_edition: "2025",
  });

  const [resolvedTemplate, setResolvedTemplate] = useState<any>(null);
  const [templatePreviewOpen, setTemplatePreviewOpen] = useState(false);
  const [pocFiles, setPocFiles] = useState<File[]>([]);
  const [analyzing, setAnalyzing] = useState(false);
  const [uploadProgress, setUploadProgress] = useState(0);
  const [warnings, setWarnings] = useState<string[]>([]);

  const [findings, setFindings] = useState<FindingItem[]>([]);
  const [stats, setStats] = useState<SeverityStats | null>(null);
  const [owaspSummary, setOwaspSummary] = useState<OwaspCategorySummary[]>([]);
  const [owaspCatalogs, setOwaspCatalogs] = useState<any>(null);

  const [editingFinding, setEditingFinding] = useState<FindingItem | null>(null);
  const [previewShotsFinding, setPreviewShotsFinding] = useState<FindingItem | null>(null);
  const [approved, setApproved] = useState(false);
  const [generating, setGenerating] = useState(false);
  const [generatedResult, setGeneratedResult] = useState<{
    id: number;
    report_code: string;
    docx_filename: string;
    has_pdf: boolean;
    qa_result: QAResult;
  } | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    api.getOwaspCatalogs().then(setOwaspCatalogs).catch(() => {});
  }, []);

  useEffect(() => {
    setError("");
    api
      .resolveTemplate(meta.assessment_category, meta.testing_methodology)
      .then(setResolvedTemplate)
      .catch((e) => setError(e.message));

    // Sync default OWASP edition when category changes
    if (meta.assessment_category === "Web Application Security Testing") {
      setMeta((m) => ({ ...m, owasp_edition: m.owasp_edition === "2021" ? "2021" : "2025" }));
    } else if (meta.assessment_category === "Mobile Application Security Testing") {
      setMeta((m) => ({ ...m, owasp_edition: "2024" }));
    } else {
      setMeta((m) => ({ ...m, owasp_edition: "2023" }));
    }
  }, [meta.assessment_category, meta.testing_methodology]);

  const handleFilesSelected = (incoming: FileList | null) => {
    if (!incoming) return;
    const valid: File[] = [];
    for (const f of Array.from(incoming)) {
      if (!f.name.toLowerCase().endsWith(".docx")) {
        setError(`Unsupported file '${f.name}'. Only .docx POC documents are accepted.`);
        continue;
      }
      if (f.size > 50 * 1024 * 1024) {
        setError(`File '${f.name}' exceeds 50 MB size limit.`);
        continue;
      }
      valid.push(f);
    }
    if (valid.length) {
      setError("");
      setPocFiles((prev) => [...prev, ...valid]);
    }
  };

  const handleAnalyze = async () => {
    if (!pocFiles.length) {
      setError("Please upload at least one POC Word (.docx) document.");
      return;
    }
    setError("");
    setAnalyzing(true);
    setUploadProgress(25);
    const timer = setInterval(() => setUploadProgress((p) => (p < 85 ? p + 10 : p)), 250);
    try {
      const res = await api.analyzePoc(pocFiles, {
        assessment_category: meta.assessment_category,
        testing_methodology: meta.testing_methodology,
        application_url: meta.application_url,
        owasp_edition: meta.owasp_edition,
        use_ai_assistance: meta.use_ai_assistance,
      });
      setUploadProgress(100);
      setFindings(res.findings);
      setStats(res.severity_stats);
      setOwaspSummary(res.owasp_summary);
      setWarnings(res.warnings || []);

      // Auto-fill extracted URL/App hints if blank
      if (res.extracted_metadata) {
        setMeta((m) => ({
          ...m,
          application_url: m.application_url || res.extracted_metadata.application_url || "",
          application_name: m.application_name || res.extracted_metadata.application_name || "",
        }));
      }
      setStep(4);
    } catch (e: any) {
      setError(e.message || "Failed to analyze POC document");
    } finally {
      clearInterval(timer);
      setAnalyzing(false);
    }
  };

  const triggerRecalculate = async (
    nextFindings: FindingItem[],
    nextOwasp: OwaspCategorySummary[] = owaspSummary,
    preserveOrder = false
  ) => {
    try {
      const res = await api.recalculate({
        assessment_category: meta.assessment_category,
        testing_methodology: meta.testing_methodology,
        findings: nextFindings,
        owasp_summary: nextOwasp,
        owasp_edition: meta.owasp_edition,
        preserve_manual_order: preserveOrder,
      });
      setFindings(res.findings);
      setStats(res.severity_stats);
      setOwaspSummary(res.owasp_summary);
    } catch (e: any) {
      setError(e.message);
    }
  };

  const updateFindingSeverity = (fid: string, sev: SeverityLevel) => {
    const updated = findings.map((f) =>
      f.finding_id === fid
        ? {
            ...f,
            severity: sev,
            review_flags: f.review_flags.filter((fl) => fl !== "Missing Severity"),
            review_status: "Reviewed" as const,
          }
        : f
    );
    triggerRecalculate(updated, owaspSummary, false);
  };

  const moveFinding = (index: number, delta: number) => {
    const target = index + delta;
    if (target < 0 || target >= findings.length) return;
    const copy = [...findings];
    const [item] = copy.splice(index, 1);
    copy.splice(target, 0, item);
    triggerRecalculate(copy, owaspSummary, true);
  };

  const deleteFinding = (fid: string) => {
    const remaining = findings.filter((f) => f.finding_id !== fid);
    triggerRecalculate(remaining, owaspSummary, false);
  };

  const deduplicateFindings = () => {
    const seen = new Set<string>();
    const unique: FindingItem[] = [];
    for (const f of findings) {
      const key = f.title.toLowerCase().replace(/[^a-z0-9]+/g, " ").trim();
      if (!seen.has(key)) {
        seen.add(key);
        unique.push({
          ...f,
          is_duplicate: false,
          review_flags: f.review_flags.filter((fl) => fl !== "Duplicate Vulnerability Name"),
        });
      }
    }
    triggerRecalculate(unique, owaspSummary, false);
  };

  const addManualFinding = () => {
    const nextNum = findings.length + 1;
    const newItem: FindingItem = {
      finding_id: `VAPT-M${Date.now().toString().slice(-4)}`,
      serial_number: nextNum,
      original_order: nextNum,
      title: "New Security Finding",
      severity: "Medium",
      affected_asset: meta.application_url || "Target Application",
      cve_cwe: "CWE-200",
      description: "Describe the security issue identified during manual testing.",
      observation: "Detail verified application behavior observed during assessment.",
      impact: "Explain the security impact on confidentiality, integrity, or availability.",
      recommendation: "Provide actionable remediation guidance.",
      references: ["https://owasp.org/"],
      new_or_repeat: "New",
      owasp_mappings: [],
      screenshots: [],
      source_doc: "Manual Entry",
      review_status: "Needs Review",
      review_flags: [],
      is_duplicate: false,
      ai_assisted: false,
      bookmark_name: `vapt_obs_${nextNum}`,
    };
    setEditingFinding(newItem);
  };

  const saveEditedFinding = () => {
    if (!editingFinding) return;
    const exists = findings.some((f) => f.finding_id === editingFinding.finding_id);
    const nextList = exists
      ? findings.map((f) => (f.finding_id === editingFinding.finding_id ? editingFinding : f))
      : [...findings, editingFinding];
    setEditingFinding(null);
    triggerRecalculate(nextList, owaspSummary, false);
  };

  const handleGenerate = async () => {
    setError("");
    if (!meta.customer_name.trim() || !meta.application_name.trim()) {
      setError("Customer Name and Application Name are required.");
      return;
    }
    if (!approved) {
      setError("Please check the approval confirmation box after reviewing all findings.");
      return;
    }
    setGenerating(true);
    try {
      const res = await api.generateReport({
        metadata: meta,
        findings,
        owasp_summary: owaspSummary,
        approved,
      });
      setGeneratedResult(res);
      setStep(5);
    } catch (e: any) {
      setError(e.message || "Failed to generate VAPT report");
    } finally {
      setGenerating(false);
    }
  };

  const availableOwaspCategories =
    owaspCatalogs?.[meta.assessment_category]?.editions?.[meta.owasp_edition || ""]?.categories || [];

  const steps = [
    { id: 1, title: "Assessment & Template" },
    { id: 2, title: "Customer & Scope" },
    { id: 3, title: "POC Upload" },
    { id: 4, title: "Review & Edit" },
    { id: 5, title: "QA & Download" },
  ];

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-white">Create New VAPT Report</h1>
        <p className="text-sm text-slate-400">
          Automated POC extraction, severity sorting, Fig X.Y captions, OWASP mapping, and template-preserving DOCX generation
        </p>
      </div>

      {/* Stepper */}
      <div className="grid grid-cols-5 gap-2">
        {steps.map((s) => (
          <button
            key={s.id}
            onClick={() => {
              if (s.id < step || (s.id === 4 && findings.length > 0)) setStep(s.id);
            }}
            className={`p-3 rounded-xl border text-left transition-colors ${
              step === s.id
                ? "bg-sky-500/15 border-sky-500/50 text-white"
                : step > s.id
                ? "bg-emerald-950/30 border-emerald-700/40 text-emerald-300"
                : "bg-slate-900 border-slate-800 text-slate-500"
            }`}
          >
            <div className="text-[11px] font-semibold uppercase tracking-wider">Step {s.id}</div>
            <div className="text-xs font-medium mt-0.5 truncate">{s.title}</div>
          </button>
        ))}
      </div>

      {error && (
        <div className="p-4 rounded-xl bg-red-950/60 border border-red-500/40 text-red-200 text-sm flex items-center gap-2.5">
          <AlertTriangle className="w-4 h-4 shrink-0 text-red-400" />
          <span>{error}</span>
        </div>
      )}

      {/* STEP 1: ASSESSMENT & AUTO TEMPLATE */}
      {step === 1 && (
        <div className="bg-slate-900 border border-slate-800 rounded-xl p-6 space-y-6">
          <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
            <div>
              <label className="block text-xs font-semibold text-slate-300 uppercase mb-2">
                1. Assessment Category *
              </label>
              <select
                value={meta.assessment_category}
                onChange={(e) => {
                  const nextCat = e.target.value as AssessmentCategory;
                  const isMob = nextCat === "Mobile Application Security Testing";
                  const validOpts = isMob ? MOBILE_PLATFORMS : WEB_API_METHODOLOGIES;
                  const nextMeth = validOpts.includes(meta.testing_methodology)
                    ? meta.testing_methodology
                    : validOpts[0];
                  setMeta({ ...meta, assessment_category: nextCat, testing_methodology: nextMeth });
                }}
                className="w-full px-3.5 py-2.5 rounded-lg bg-slate-950 border border-slate-700 text-slate-100 text-sm"
              >
                {CATEGORIES.map((c) => (
                  <option key={c} value={c}>
                    {c}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-300 uppercase mb-2">
                {meta.assessment_category === "Mobile Application Security Testing"
                  ? "2. Mobile Platform *"
                  : "2. Testing Methodology *"}
              </label>
              <select
                value={meta.testing_methodology}
                onChange={(e) => setMeta({ ...meta, testing_methodology: e.target.value as TestingMethodology })}
                className="w-full px-3.5 py-2.5 rounded-lg bg-slate-950 border border-slate-700 text-slate-100 text-sm"
              >
                {(meta.assessment_category === "Mobile Application Security Testing"
                  ? MOBILE_PLATFORMS
                  : WEB_API_METHODOLOGIES
                ).map((m) => (
                  <option key={m} value={m}>
                    {m}
                  </option>
                ))}
              </select>
            </div>
          </div>

          {/* Automatic Template Card */}
          <div className="p-5 rounded-xl bg-slate-950 border border-slate-800">
            <div className="flex flex-wrap items-center justify-between gap-4">
              <div>
                <div className="text-xs font-semibold text-sky-400 uppercase tracking-wider">
                  Automatically Selected VAPT Template
                </div>
                {resolvedTemplate ? (
                  <div className="mt-1.5 space-y-1">
                    <div className="text-base font-semibold text-white flex items-center gap-2">
                      <FileText className="w-4 h-4 text-sky-400" />
                      {resolvedTemplate.filename || resolvedTemplate.template_key}
                    </div>
                    <div className="text-xs text-slate-400">
                      Version {resolvedTemplate.version || "1.0.0"} ·{" "}
                      {resolvedTemplate.is_custom ? "Custom Master Template" : "Sanitized Reference Template"} ·{" "}
                      {resolvedTemplate.preview?.tables_count ?? 14} preserved tables ·{" "}
                      {resolvedTemplate.preview?.header_logo_count ?? 0} header logos
                    </div>
                  </div>
                ) : (
                  <div className="text-sm text-slate-400 mt-1">Resolving template...</div>
                )}
              </div>

              <div className="flex items-center gap-3">
                {resolvedTemplate?.is_available ? (
                  <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-emerald-950/70 border border-emerald-600/40 text-emerald-300 text-xs font-semibold">
                    <CheckCircle2 className="w-3.5 h-3.5" /> Available
                  </span>
                ) : (
                  <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-red-950/70 border border-red-600/40 text-red-300 text-xs font-semibold">
                    <AlertTriangle className="w-3.5 h-3.5" /> Missing
                  </span>
                )}
                {resolvedTemplate?.is_available && (
                  <button
                    type="button"
                    onClick={() => setTemplatePreviewOpen(true)}
                    className="px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs font-medium text-slate-200 flex items-center gap-1.5"
                  >
                    <Eye className="w-3.5 h-3.5" /> Preview Structure
                  </button>
                )}
              </div>
            </div>
          </div>

          <div className="flex justify-end">
            <button
              type="button"
              disabled={!resolvedTemplate?.is_available}
              onClick={() => setStep(2)}
              className="px-5 py-2.5 rounded-xl bg-sky-600 hover:bg-sky-500 disabled:opacity-40 text-white text-sm font-semibold"
            >
              Continue to Customer Details →
            </button>
          </div>
        </div>
      )}

      {/* STEP 2: CUSTOMER & APPLICATION DETAILS */}
      {step === 2 && (
        <div className="bg-slate-900 border border-slate-800 rounded-xl p-6 space-y-5">
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-medium text-slate-300 mb-1">Customer Name *</label>
              <input
                type="text"
                placeholder="e.g., Customer Name"
                value={meta.customer_name}
                onChange={(e) => setMeta({ ...meta, customer_name: e.target.value })}
                className="w-full px-3.5 py-2 rounded-lg bg-slate-950 border border-slate-700 text-sm text-white"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-300 mb-1">Application Name *</label>
              <input
                type="text"
                placeholder="e.g., Application Portal"
                value={meta.application_name}
                onChange={(e) => setMeta({ ...meta, application_name: e.target.value })}
                className="w-full px-3.5 py-2 rounded-lg bg-slate-950 border border-slate-700 text-sm text-white"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-300 mb-1">Application URL / API Base URL</label>
              <input
                type="text"
                placeholder="https://app.example.com"
                value={meta.application_url}
                onChange={(e) => setMeta({ ...meta, application_url: e.target.value })}
                className="w-full px-3.5 py-2 rounded-lg bg-slate-950 border border-slate-700 text-sm text-white"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-300 mb-1">Document ID (Optional)</label>
              <input
                type="text"
                placeholder="Leave blank or enter manually"
                value={meta.document_id}
                onChange={(e) => setMeta({ ...meta, document_id: e.target.value })}
                className="w-full px-3.5 py-2 rounded-lg bg-slate-950 border border-slate-700 text-sm text-white"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-300 mb-1">Assessment Start Date</label>
              <input
                type="date"
                value={meta.assessment_start_date}
                onChange={(e) => setMeta({ ...meta, assessment_start_date: e.target.value })}
                className="w-full px-3.5 py-2 rounded-lg bg-slate-950 border border-slate-700 text-sm text-white"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-300 mb-1">Assessment End Date</label>
              <input
                type="date"
                value={meta.assessment_end_date}
                onChange={(e) => setMeta({ ...meta, assessment_end_date: e.target.value })}
                className="w-full px-3.5 py-2 rounded-lg bg-slate-950 border border-slate-700 text-sm text-white"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-300 mb-1">Report Date</label>
              <input
                type="date"
                value={meta.report_date}
                onChange={(e) => setMeta({ ...meta, report_date: e.target.value })}
                className="w-full px-3.5 py-2 rounded-lg bg-slate-950 border border-slate-700 text-sm text-white"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-300 mb-1">Report Version</label>
              <input
                type="text"
                value={meta.report_version}
                onChange={(e) => setMeta({ ...meta, report_version: e.target.value })}
                className="w-full px-3.5 py-2 rounded-lg bg-slate-950 border border-slate-700 text-sm text-white"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-300 mb-1">Prepared By</label>
              <input
                type="text"
                value={meta.prepared_by}
                onChange={(e) => setMeta({ ...meta, prepared_by: e.target.value })}
                className="w-full px-3.5 py-2 rounded-lg bg-slate-950 border border-slate-700 text-sm text-white"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-300 mb-1">Reviewed By (Optional)</label>
              <input
                type="text"
                placeholder="Lead Security Reviewer"
                value={meta.reviewed_by}
                onChange={(e) => setMeta({ ...meta, reviewed_by: e.target.value })}
                className="w-full px-3.5 py-2 rounded-lg bg-slate-950 border border-slate-700 text-sm text-white"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-300 mb-1">Testing Environment</label>
              <input
                type="text"
                value={meta.testing_environment}
                onChange={(e) => setMeta({ ...meta, testing_environment: e.target.value })}
                className="w-full px-3.5 py-2 rounded-lg bg-slate-950 border border-slate-700 text-sm text-white"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-300 mb-1">OWASP Edition</label>
              <select
                value={meta.owasp_edition}
                onChange={(e) => setMeta({ ...meta, owasp_edition: e.target.value })}
                className="w-full px-3.5 py-2 rounded-lg bg-slate-950 border border-slate-700 text-sm text-white"
              >
                {meta.assessment_category === "Web Application Security Testing" && (
                  <>
                    <option value="2025">OWASP Top 10:2025</option>
                    <option value="2021">OWASP Top 10:2021</option>
                  </>
                )}
                {meta.assessment_category === "Mobile Application Security Testing" && (
                  <option value="2024">OWASP Mobile Top 10:2024 / MASVS</option>
                )}
                {meta.assessment_category === "API Security Testing" && (
                  <option value="2023">OWASP API Security Top 10:2023</option>
                )}
              </select>
            </div>
            <div className="md:col-span-2">
              <label className="block text-xs font-medium text-slate-300 mb-1">Engagement Scope (Optional)</label>
              <textarea
                rows={2}
                placeholder="Leave blank or enter engagement scope manually"
                value={meta.scope_notes}
                onChange={(e) => setMeta({ ...meta, scope_notes: e.target.value })}
                className="w-full px-3.5 py-2 rounded-lg bg-slate-950 border border-slate-700 text-sm text-white"
              />
            </div>
          </div>

          <div className="flex items-center justify-between pt-2">
            <button
              type="button"
              onClick={() => setStep(1)}
              className="px-4 py-2 rounded-lg bg-slate-800 hover:bg-slate-700 text-sm text-slate-200"
            >
              ← Back
            </button>
            <button
              type="button"
              onClick={() => setStep(3)}
              className="px-5 py-2.5 rounded-xl bg-sky-600 hover:bg-sky-500 text-white text-sm font-semibold"
            >
              Continue to POC Upload →
            </button>
          </div>
        </div>
      )}

      {/* STEP 3: POC DOCUMENT UPLOAD */}
      {step === 3 && (
        <div className="bg-slate-900 border border-slate-800 rounded-xl p-6 space-y-5">
          <div
            onDragOver={(e) => e.preventDefault()}
            onDrop={(e) => {
              e.preventDefault();
              handleFilesSelected(e.dataTransfer.files);
            }}
            className="border-2 border-dashed border-slate-700 hover:border-sky-500/70 rounded-2xl p-10 text-center bg-slate-950/60 transition-colors"
          >
            <UploadCloud className="w-10 h-10 text-sky-400 mx-auto mb-3" />
            <div className="text-base font-semibold text-white">
              Drag & drop one or more POC Word (.docx) files
            </div>
            <p className="text-xs text-slate-400 mt-1">
              Contains only Vulnerability Name, Severity, and POC Screenshots. Max 50 MB per file.
            </p>
            <label className="mt-4 inline-block px-4 py-2 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs font-semibold text-sky-300 cursor-pointer border border-slate-700">
              Browse DOCX Files
              <input
                type="file"
                accept=".docx"
                multiple
                className="hidden"
                onChange={(e) => handleFilesSelected(e.target.files)}
              />
            </label>
          </div>

          {pocFiles.length > 0 && (
            <div className="space-y-2">
              <div className="text-xs font-semibold text-slate-400 uppercase">Queued POC Documents ({pocFiles.length})</div>
              {pocFiles.map((f, idx) => (
                <div
                  key={`${f.name}-${idx}`}
                  className="flex items-center justify-between p-3 rounded-lg bg-slate-950 border border-slate-800"
                >
                  <div className="flex items-center gap-3">
                    <FileText className="w-4 h-4 text-sky-400" />
                    <div>
                      <div className="text-sm font-medium text-white">{f.name}</div>
                      <div className="text-xs text-slate-400">{(f.size / 1024).toFixed(1)} KB</div>
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={() => setPocFiles(pocFiles.filter((_, i) => i !== idx))}
                    className="p-1.5 text-slate-400 hover:text-red-400"
                  >
                    <Trash2 className="w-4 h-4" />
                  </button>
                </div>
              ))}
            </div>
          )}

          {analyzing && (
            <div className="space-y-1.5">
              <div className="flex justify-between text-xs text-sky-300">
                <span>Extracting findings, sorting by severity, mapping OWASP, and generating observations...</span>
                <span>{uploadProgress}%</span>
              </div>
              <div className="h-2 bg-slate-800 rounded-full overflow-hidden">
                <div className="h-full bg-sky-500 transition-all duration-200" style={{ width: `${uploadProgress}%` }} />
              </div>
            </div>
          )}

          <div className="flex items-center justify-between pt-2">
            <button
              type="button"
              onClick={() => setStep(2)}
              className="px-4 py-2 rounded-lg bg-slate-800 hover:bg-slate-700 text-sm text-slate-200"
            >
              ← Back
            </button>
            <button
              type="button"
              disabled={analyzing || pocFiles.length === 0}
              onClick={handleAnalyze}
              className="px-5 py-2.5 rounded-xl bg-sky-600 hover:bg-sky-500 disabled:opacity-40 text-white text-sm font-semibold flex items-center gap-2"
            >
              <Sparkles className="w-4 h-4" />
              {analyzing ? "Analyzing POC..." : "Analyze POC Documents"}
            </button>
          </div>
        </div>
      )}

      {/* STEP 4: FINDINGS REVIEW & EDITING DASHBOARD */}
      {step === 4 && stats && (
        <div className="space-y-6">
          {/* Dynamic Severity Summary Strip */}
          <div className="grid grid-cols-2 sm:grid-cols-6 gap-3">
            <div className="bg-slate-900 border border-slate-800 rounded-xl p-3.5">
              <div className="text-xs text-slate-400">Total</div>
              <div className="text-2xl font-bold text-white">{stats.total}</div>
            </div>
            {(["Critical", "High", "Medium", "Low", "Informational"] as SeverityLevel[]).map((sev) => (
              <div key={sev} className="bg-slate-900 border border-slate-800 rounded-xl p-3.5">
                <div className="text-xs text-slate-400">{sev}</div>
                <div className="text-2xl font-bold text-white">
                  {stats[sev]}{" "}
                  <span className="text-xs font-normal text-slate-400">
                    ({stats.percentages[sev] ?? 0}%)
                  </span>
                </div>
              </div>
            ))}
          </div>

          {warnings.length > 0 && (
            <div className="p-4 rounded-xl bg-amber-950/40 border border-amber-600/40 text-amber-200 text-xs space-y-1">
              <div className="font-semibold flex items-center gap-1.5">
                <AlertTriangle className="w-4 h-4 text-amber-400" />
                Review Warnings ({warnings.length})
              </div>
              {warnings.map((w, i) => (
                <div key={i}>• {w}</div>
              ))}
            </div>
          )}

          {/* Findings Table */}
          <div className="bg-slate-900 border border-slate-800 rounded-xl p-5 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <h2 className="text-base font-semibold text-white">
                Extracted Findings Review ({findings.length})
              </h2>
              <div className="flex items-center gap-2">
                {findings.some((f) => f.is_duplicate) && (
                  <button
                    type="button"
                    onClick={deduplicateFindings}
                    className="px-3 py-1.5 rounded-lg bg-amber-900/60 hover:bg-amber-800 text-amber-200 text-xs font-medium border border-amber-600/40"
                  >
                    Remove Duplicates
                  </button>
                )}
                <button
                  type="button"
                  onClick={addManualFinding}
                  className="px-3 py-1.5 rounded-lg bg-sky-600 hover:bg-sky-500 text-white text-xs font-semibold flex items-center gap-1"
                >
                  <Plus className="w-3.5 h-3.5" /> Add Finding
                </button>
              </div>
            </div>

            <div className="overflow-x-auto">
              <table className="w-full text-sm text-left">
                <thead className="text-xs text-slate-400 border-b border-slate-800">
                  <tr>
                    <th className="py-2 pr-3">S.No</th>
                    <th className="py-2 pr-3">Vulnerability Name</th>
                    <th className="py-2 pr-3">Severity</th>
                    <th className="py-2 pr-3">OWASP Mapping</th>
                    <th className="py-2 pr-3">Screenshots</th>
                    <th className="py-2 pr-3">Review Status</th>
                    <th className="py-2">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/70">
                  {findings.map((f, idx) => (
                    <tr key={f.finding_id} className="hover:bg-slate-800/30">
                      <td className="py-3 pr-3 font-mono text-xs text-sky-400 font-semibold">
                        <div>#{f.serial_number}</div>
                        <div className="text-[10px] text-slate-500">{f.finding_id}</div>
                      </td>
                      <td className="py-3 pr-3 max-w-xs">
                        <div className="font-medium text-white">{f.title}</div>
                        <div className="text-[11px] text-slate-400 truncate">{f.affected_asset}</div>
                      </td>
                      <td className="py-3 pr-3">
                        <select
                          value={f.severity || ""}
                          onChange={(e) => updateFindingSeverity(f.finding_id, e.target.value as SeverityLevel)}
                          className="px-2 py-1 rounded-md bg-slate-950 border border-slate-700 text-xs text-slate-100"
                        >
                          <option value="" disabled>
                            Select Severity
                          </option>
                          {SEVERITIES.map((s) => (
                            <option key={s} value={s}>
                              {s}
                            </option>
                          ))}
                        </select>
                      </td>
                      <td className="py-3 pr-3 text-xs">
                        {f.owasp_mappings.map((m, i) => (
                          <div key={i} className="flex items-center gap-1.5">
                            <span className="font-semibold text-sky-300">{m.code}</span>
                            <span className="text-slate-300 truncate max-w-[160px]">{m.name}</span>
                            {m.is_ambiguous && (
                              <span className="px-1.5 py-0.5 rounded bg-amber-950 text-amber-300 text-[10px]">
                                Ambiguous
                              </span>
                            )}
                          </div>
                        ))}
                      </td>
                      <td className="py-3 pr-3">
                        <button
                          type="button"
                          onClick={() => setPreviewShotsFinding(f)}
                          className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md bg-slate-800 hover:bg-slate-700 text-xs text-slate-200"
                        >
                          <ImageIcon className="w-3.5 h-3.5 text-sky-400" />
                          {f.screenshots.length}
                        </button>
                      </td>
                      <td className="py-3 pr-3">
                        <span
                          className={`px-2 py-0.5 rounded-full text-[11px] font-semibold ${
                            f.review_status === "Needs Review"
                              ? "bg-amber-950/70 text-amber-300 border border-amber-700/40"
                              : "bg-emerald-950/70 text-emerald-300 border border-emerald-700/40"
                          }`}
                        >
                          {f.review_status}
                        </span>
                      </td>
                      <td className="py-3">
                        <div className="flex items-center gap-1">
                          <button
                            type="button"
                            onClick={() => moveFinding(idx, -1)}
                            disabled={idx === 0}
                            title="Move Up"
                            className="p-1.5 rounded bg-slate-800 hover:bg-slate-700 disabled:opacity-30 text-slate-300"
                          >
                            <ArrowUp className="w-3.5 h-3.5" />
                          </button>
                          <button
                            type="button"
                            onClick={() => moveFinding(idx, 1)}
                            disabled={idx === findings.length - 1}
                            title="Move Down"
                            className="p-1.5 rounded bg-slate-800 hover:bg-slate-700 disabled:opacity-30 text-slate-300"
                          >
                            <ArrowDown className="w-3.5 h-3.5" />
                          </button>
                          <button
                            type="button"
                            onClick={() => setEditingFinding({ ...f })}
                            title="Edit Details"
                            className="p-1.5 rounded bg-slate-800 hover:bg-sky-700 text-sky-300"
                          >
                            <Edit3 className="w-3.5 h-3.5" />
                          </button>
                          <button
                            type="button"
                            onClick={() => deleteFinding(f.finding_id)}
                            title="Delete"
                            className="p-1.5 rounded bg-slate-800 hover:bg-red-800 text-red-300"
                          >
                            <Trash2 className="w-3.5 h-3.5" />
                          </button>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          {/* Evidence-Based OWASP Status Review */}
          <div className="bg-slate-900 border border-slate-800 rounded-xl p-5 space-y-3">
            <div className="flex items-center justify-between">
              <h2 className="text-base font-semibold text-white">
                OWASP Application State (Evidence-Based Review)
              </h2>
              <span className="text-xs text-slate-400">
                Categories without POC findings default to &quot;Not Tested&quot; unless explicitly verified Safe.
              </span>
            </div>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
              {owaspSummary.map((o) => (
                <div
                  key={o.code}
                  className="p-3 rounded-lg bg-slate-950 border border-slate-800 flex items-center justify-between gap-3"
                >
                  <div className="min-w-0">
                    <div className="text-xs font-semibold text-white truncate">
                      {o.number}. {o.name}
                    </div>
                    <div className="text-[11px] text-slate-400 truncate">{o.justification}</div>
                  </div>
                  <select
                    value={o.status}
                    onChange={(e) => {
                      const next = owaspSummary.map((item) =>
                        item.code === o.code
                          ? { ...item, status: e.target.value as OwaspStatus, justification: "Updated by assessor review." }
                          : item
                      );
                      setOwaspSummary(next);
                    }}
                    className="px-2 py-1 rounded bg-slate-900 border border-slate-700 text-xs text-slate-100 shrink-0"
                  >
                    {OWASP_STATUSES.map((st) => (
                      <option key={st} value={st}>
                        {st}
                      </option>
                    ))}
                  </select>
                </div>
              ))}
            </div>
          </div>

          {/* Customer/App confirmation & approval */}
          <div className="bg-slate-900 border border-slate-800 rounded-xl p-5 space-y-4">
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 text-xs">
              <div className="p-3 rounded-lg bg-slate-950 border border-slate-800">
                <span className="text-slate-400">Customer Name:</span>{" "}
                <input
                  value={meta.customer_name}
                  onChange={(e) => setMeta({ ...meta, customer_name: e.target.value })}
                  placeholder="Enter Customer Name *"
                  className="mt-1 w-full px-2.5 py-1.5 rounded bg-slate-900 border border-slate-700 text-white"
                />
              </div>
              <div className="p-3 rounded-lg bg-slate-950 border border-slate-800">
                <span className="text-slate-400">Application Name:</span>{" "}
                <input
                  value={meta.application_name}
                  onChange={(e) => setMeta({ ...meta, application_name: e.target.value })}
                  placeholder="Enter Application Name *"
                  className="mt-1 w-full px-2.5 py-1.5 rounded bg-slate-900 border border-slate-700 text-white"
                />
              </div>
              <div className="p-3 rounded-lg bg-slate-950 border border-slate-800">
                <span className="text-slate-400">Template:</span>
                <div className="mt-2 font-semibold text-sky-300">{resolvedTemplate?.filename}</div>
              </div>
            </div>

            <label className="flex items-center gap-3 p-3 rounded-lg bg-slate-950 border border-slate-800 cursor-pointer">
              <input
                type="checkbox"
                checked={approved}
                onChange={(e) => setApproved(e.target.checked)}
                className="w-4 h-4 accent-sky-500"
              />
              <span className="text-sm text-slate-200">
                I have reviewed and approved all vulnerability severities, descriptions, OWASP statuses, and Fig X.Y evidence captions.
              </span>
            </label>

            <div className="flex items-center justify-between">
              <button
                type="button"
                onClick={() => setStep(3)}
                className="px-4 py-2 rounded-lg bg-slate-800 hover:bg-slate-700 text-sm text-slate-200"
              >
                ← Back to POC Upload
              </button>
              <button
                type="button"
                disabled={generating || !approved}
                onClick={handleGenerate}
                className="px-6 py-2.5 rounded-xl bg-emerald-600 hover:bg-emerald-500 disabled:opacity-40 text-white text-sm font-semibold flex items-center gap-2"
              >
                <ShieldCheck className="w-4 h-4" />
                {generating ? "Generating VAPT Report..." : "Generate VAPT Report"}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* STEP 5: QA VERIFICATION & DOWNLOADS */}
      {step === 5 && generatedResult && (
        <div className="space-y-6">
          <div className="bg-slate-900 border border-slate-800 rounded-xl p-6 space-y-5">
            <div className="flex flex-wrap items-center justify-between gap-4">
              <div>
                <div className="text-xs font-semibold text-emerald-400 uppercase tracking-wider">
                  VAPT Report Ready ({generatedResult.report_code})
                </div>
                <h2 className="text-xl font-bold text-white mt-1">{generatedResult.docx_filename}</h2>
              </div>
              <div className="text-right">
                <div className="text-xs text-slate-400">QA Readiness Score</div>
                <div
                  className={`text-3xl font-bold ${
                    generatedResult.qa_result.passed ? "text-emerald-400" : "text-amber-400"
                  }`}
                >
                  {generatedResult.qa_result.readiness_score}%
                </div>
              </div>
            </div>

            <div className="flex flex-wrap gap-3">
              <button
                type="button"
                onClick={() =>
                  downloadProtectedFile(
                    `/api/reports/${generatedResult.id}/download/docx`,
                    generatedResult.docx_filename
                  )
                }
                className="px-4 py-2.5 rounded-xl bg-sky-600 hover:bg-sky-500 text-white text-sm font-semibold flex items-center gap-2"
              >
                <Download className="w-4 h-4" /> Download Final DOCX
              </button>
              <button
                type="button"
                onClick={() =>
                  downloadProtectedFile(
                    `/api/reports/${generatedResult.id}/download/pdf`,
                    generatedResult.docx_filename.replace(/\.docx$/i, ".pdf")
                  )
                }
                className="px-4 py-2.5 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-100 text-sm font-medium flex items-center gap-2 border border-slate-700"
              >
                <Download className="w-4 h-4" /> Download PDF
              </button>
              <button
                type="button"
                onClick={() =>
                  downloadProtectedFile(
                    `/api/reports/${generatedResult.id}/download/summary_xlsx`,
                    generatedResult.docx_filename.replace(/\.docx$/i, "_Vulnerability_Summary.xlsx")
                  )
                }
                className="px-4 py-2.5 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-100 text-sm font-medium flex items-center gap-2 border border-slate-700"
              >
                <Download className="w-4 h-4" /> Vulnerability Summary XLSX
              </button>
              <button
                type="button"
                onClick={() =>
                  downloadProtectedFile(
                    `/api/reports/${generatedResult.id}/download/owasp_xlsx`,
                    generatedResult.docx_filename.replace(/\.docx$/i, "_OWASP_Summary.xlsx")
                  )
                }
                className="px-4 py-2.5 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-100 text-sm font-medium flex items-center gap-2 border border-slate-700"
              >
                <Download className="w-4 h-4" /> OWASP Summary XLSX
              </button>
            </div>

            {/* QA Checks Breakdown */}
            <div>
              <h3 className="text-sm font-semibold text-white mb-3">Automated Quality Assurance Checks</h3>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5">
                {generatedResult.qa_result.checks.map((chk, i) => (
                  <div
                    key={i}
                    className={`p-3 rounded-lg border text-xs flex items-start gap-2.5 ${
                      chk.passed
                        ? "bg-emerald-950/25 border-emerald-700/30 text-emerald-200"
                        : "bg-red-950/35 border-red-700/40 text-red-200"
                    }`}
                  >
                    {chk.passed ? (
                      <CheckCircle2 className="w-4 h-4 text-emerald-400 shrink-0 mt-0.5" />
                    ) : (
                      <AlertTriangle className="w-4 h-4 text-red-400 shrink-0 mt-0.5" />
                    )}
                    <div>
                      <div className="font-semibold">{chk.check_name}</div>
                      <div className="text-slate-400 mt-0.5">{chk.message}</div>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Template Preview Modal */}
      {templatePreviewOpen && resolvedTemplate && (
        <div className="fixed inset-0 bg-black/70 flex items-center justify-center p-4 z-50">
          <div className="bg-slate-900 border border-slate-700 rounded-2xl max-w-2xl w-full p-6 space-y-4 max-h-[85vh] overflow-y-auto">
            <div className="flex items-center justify-between">
              <h3 className="text-lg font-bold text-white">{resolvedTemplate.display_name}</h3>
              <button onClick={() => setTemplatePreviewOpen(false)} className="text-slate-400 hover:text-white">
                <X className="w-5 h-5" />
              </button>
            </div>
            <div className="text-xs text-slate-400">
              File: {resolvedTemplate.filename} · Version: {resolvedTemplate.version}
            </div>
            <div className="space-y-2">
              <div className="text-xs font-semibold text-sky-400 uppercase">Preserved Document Sections</div>
              <div className="grid grid-cols-1 gap-1.5 text-xs">
                {resolvedTemplate.preview?.headings?.map((h: any, idx: number) => (
                  <div key={idx} className="px-3 py-1.5 rounded bg-slate-950 border border-slate-800 text-slate-200">
                    <span className="text-slate-500 mr-2">[{h.style}]</span>
                    {h.text}
                  </div>
                ))}
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Edit Finding Modal */}
      {editingFinding && (
        <div className="fixed inset-0 bg-black/75 flex items-center justify-center p-4 z-50">
          <div className="bg-slate-900 border border-slate-700 rounded-2xl max-w-3xl w-full p-6 space-y-4 max-h-[90vh] overflow-y-auto">
            <div className="flex items-center justify-between">
              <h3 className="text-lg font-bold text-white">
                Edit Finding ({editingFinding.finding_id})
              </h3>
              <button onClick={() => setEditingFinding(null)} className="text-slate-400 hover:text-white">
                <X className="w-5 h-5" />
              </button>
            </div>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-sm">
              <div className="md:col-span-2">
                <label className="block text-xs text-slate-400 mb-1">Vulnerability Name</label>
                <input
                  value={editingFinding.title}
                  onChange={(e) => setEditingFinding({ ...editingFinding, title: e.target.value })}
                  className="w-full px-3 py-2 rounded-lg bg-slate-950 border border-slate-700 text-white"
                />
              </div>
              <div>
                <label className="block text-xs text-slate-400 mb-1">Severity</label>
                <select
                  value={editingFinding.severity || "Medium"}
                  onChange={(e) =>
                    setEditingFinding({ ...editingFinding, severity: e.target.value as SeverityLevel })
                  }
                  className="w-full px-3 py-2 rounded-lg bg-slate-950 border border-slate-700 text-white"
                >
                  {SEVERITIES.map((s) => (
                    <option key={s} value={s}>
                      {s}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block text-xs text-slate-400 mb-1">CVE / CWE</label>
                <input
                  value={editingFinding.cve_cwe}
                  onChange={(e) => setEditingFinding({ ...editingFinding, cve_cwe: e.target.value })}
                  className="w-full px-3 py-2 rounded-lg bg-slate-950 border border-slate-700 text-white"
                />
              </div>
              <div>
                <label className="block text-xs text-slate-400 mb-1">Affected Asset / URL</label>
                <input
                  value={editingFinding.affected_asset}
                  onChange={(e) => setEditingFinding({ ...editingFinding, affected_asset: e.target.value })}
                  className="w-full px-3 py-2 rounded-lg bg-slate-950 border border-slate-700 text-white"
                />
              </div>
              <div>
                <label className="block text-xs text-slate-400 mb-1">OWASP Category Override</label>
                <select
                  value={editingFinding.owasp_mappings?.[0]?.code || ""}
                  onChange={(e) => {
                    const cat = availableOwaspCategories.find((c: any) => c.code === e.target.value);
                    if (cat) {
                      const prevName = editingFinding.owasp_mappings?.[0]?.name || "";
                      let baseTitle = editingFinding.title;
                      if (prevName && baseTitle.toLowerCase().startsWith(`${prevName.toLowerCase()} - `)) {
                        baseTitle = baseTitle.slice(prevName.length + 3);
                      }
                      const nextTitle = baseTitle.toLowerCase().startsWith(cat.name.toLowerCase())
                        ? baseTitle
                        : `${cat.name} - ${baseTitle}`;
                      setEditingFinding({
                        ...editingFinding,
                        title: nextTitle,
                        owasp_mappings: [
                          {
                            code: cat.code,
                            name: cat.name,
                            standard: meta.assessment_category,
                            edition: meta.owasp_edition || "",
                            confidence: 1.0,
                            is_ambiguous: false,
                            rationale: "Manually assigned by assessor.",
                          },
                        ],
                      });
                    }
                  }}
                  className="w-full px-3 py-2 rounded-lg bg-slate-950 border border-slate-700 text-white"
                >
                  {availableOwaspCategories.map((c: any) => (
                    <option key={c.code} value={c.code}>
                      {c.code} – {c.name}
                    </option>
                  ))}
                </select>
              </div>
              <div className="md:col-span-2">
                <label className="block text-xs text-slate-400 mb-1">Description</label>
                <textarea
                  rows={2}
                  value={editingFinding.description}
                  onChange={(e) => setEditingFinding({ ...editingFinding, description: e.target.value })}
                  className="w-full px-3 py-2 rounded-lg bg-slate-950 border border-slate-700 text-white"
                />
              </div>
              <div className="md:col-span-2">
                <label className="block text-xs text-slate-400 mb-1">Detailed Observation</label>
                <textarea
                  rows={2}
                  value={editingFinding.observation}
                  onChange={(e) => setEditingFinding({ ...editingFinding, observation: e.target.value })}
                  className="w-full px-3 py-2 rounded-lg bg-slate-950 border border-slate-700 text-white"
                />
              </div>
              <div className="md:col-span-2">
                <label className="block text-xs text-slate-400 mb-1">Security Impact</label>
                <textarea
                  rows={2}
                  value={editingFinding.impact}
                  onChange={(e) => setEditingFinding({ ...editingFinding, impact: e.target.value })}
                  className="w-full px-3 py-2 rounded-lg bg-slate-950 border border-slate-700 text-white"
                />
              </div>
              <div className="md:col-span-2">
                <label className="block text-xs text-slate-400 mb-1">Recommendation</label>
                <textarea
                  rows={2}
                  value={editingFinding.recommendation}
                  onChange={(e) => setEditingFinding({ ...editingFinding, recommendation: e.target.value })}
                  className="w-full px-3 py-2 rounded-lg bg-slate-950 border border-slate-700 text-white"
                />
              </div>
            </div>
            <div className="flex justify-end gap-3 pt-2">
              <button
                type="button"
                onClick={() => setEditingFinding(null)}
                className="px-4 py-2 rounded-lg bg-slate-800 text-slate-200 text-sm"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={saveEditedFinding}
                className="px-5 py-2 rounded-lg bg-sky-600 hover:bg-sky-500 text-white text-sm font-semibold"
              >
                Save & Recalculate
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Screenshots Lightbox Modal */}
      {previewShotsFinding && (
        <div className="fixed inset-0 bg-black/80 flex items-center justify-center p-4 z-50">
          <div className="bg-slate-900 border border-slate-700 rounded-2xl max-w-4xl w-full p-6 space-y-4 max-h-[90vh] overflow-y-auto">
            <div className="flex items-center justify-between">
              <div>
                <h3 className="text-lg font-bold text-white">{previewShotsFinding.title}</h3>
                <div className="flex items-center gap-2 mt-1">
                  <SeverityBadge severity={previewShotsFinding.severity} />
                  <span className="text-xs text-slate-400">
                    {previewShotsFinding.screenshots.length} POC screenshot(s)
                  </span>
                </div>
              </div>
              <button onClick={() => setPreviewShotsFinding(null)} className="text-slate-400 hover:text-white">
                <X className="w-5 h-5" />
              </button>
            </div>
            {previewShotsFinding.screenshots.length === 0 ? (
              <div className="p-8 text-center text-slate-400 text-sm">No screenshots attached to this finding.</div>
            ) : (
              <div className="space-y-5">
                {previewShotsFinding.screenshots.map((shot) => (
                  <div key={shot.image_id} className="p-4 rounded-xl bg-slate-950 border border-slate-800 space-y-2">
                    <div className="text-xs font-semibold text-sky-300">{shot.caption}</div>
                    <img
                      src={`data:${shot.content_type};base64,${shot.data_base64}`}
                      alt={shot.caption}
                      className="max-w-full rounded-lg border border-slate-800 mx-auto"
                    />
                    <div className="text-[11px] text-slate-500 text-center">
                      {shot.filename} · {shot.width}×{shot.height}px · {(shot.size_bytes / 1024).toFixed(1)} KB
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
};
