import {
  DashboardStats,
  FindingItem,
  GeneratedReportRecord,
  OwaspCategorySummary,
  ReportMetadataInput,
  TemplateItem,
  UserSession,
} from "../types";

const SESSION_KEY = "vapt_workspace_session";

export function getSavedSession(): UserSession | null {
  try {
    const raw = localStorage.getItem(SESSION_KEY);
    return raw ? (JSON.parse(raw) as UserSession) : null;
  } catch {
    return null;
  }
}

export function saveSession(session: UserSession | null): void {
  if (!session) {
    localStorage.removeItem(SESSION_KEY);
  } else {
    localStorage.setItem(SESSION_KEY, JSON.stringify(session));
  }
}

async function apiFetch<T>(path: string, init: RequestInit = {}): Promise<T> {
  const session = getSavedSession();
  const headers = new Headers(init.headers || {});
  if (session?.access_token) {
    headers.set("Authorization", `Bearer ${session.access_token}`);
  }
  if (!(init.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  const res = await fetch(path, { ...init, headers });
  if (res.status === 401) {
    saveSession(null);
    window.dispatchEvent(new Event("vapt-unauthorized"));
  }
  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const err = await res.json();
      detail = err.detail || detail;
    } catch {
      // ignore
    }
    throw new Error(detail);
  }
  return (await res.json()) as T;
}

export async function downloadProtectedFile(path: string, filename: string): Promise<void> {
  const session = getSavedSession();
  const headers = new Headers();
  if (session?.access_token) {
    headers.set("Authorization", `Bearer ${session.access_token}`);
  }
  const res = await fetch(path, { headers });
  if (!res.ok) {
    let detail = `Download failed (${res.status})`;
    try {
      const err = await res.json();
      detail = err.detail || detail;
    } catch {
      // ignore
    }
    throw new Error(detail);
  }
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

export const api = {
  login: (username: string, password: string) =>
    apiFetch<UserSession>("/api/auth/login", {
      method: "POST",
      body: JSON.stringify({ username, password }),
    }),
  getDashboardStats: () => apiFetch<DashboardStats>("/api/dashboard/stats"),
  listTemplates: () => apiFetch<TemplateItem[]>("/api/templates"),
  resolveTemplate: (category: string, methodology: string) =>
    apiFetch<any>(
      `/api/templates/resolve?assessment_category=${encodeURIComponent(category)}&testing_methodology=${encodeURIComponent(methodology)}`
    ),
  previewTemplate: (key: string) => apiFetch<any>(`/api/templates/${key}/preview`),
  replaceTemplate: (key: string, file: File, stripLogos: boolean, notes: string) => {
    const fd = new FormData();
    fd.append("file", file);
    fd.append("strip_logos", String(stripLogos));
    fd.append("notes", notes);
    return apiFetch<TemplateItem>(`/api/templates/${key}/replace`, { method: "POST", body: fd });
  },
  recoverTemplateVersion: (key: string, versionId: number) =>
    apiFetch<TemplateItem>(`/api/templates/${key}/recover/${versionId}`, { method: "POST" }),
  analyzePoc: (
    files: File[],
    params: {
      assessment_category: string;
      testing_methodology: string;
      application_url: string;
      owasp_edition?: string;
      use_ai_assistance: boolean;
    }
  ) => {
    const fd = new FormData();
    files.forEach((f) => fd.append("files", f));
    fd.append("assessment_category", params.assessment_category);
    fd.append("testing_methodology", params.testing_methodology);
    fd.append("application_url", params.application_url);
    if (params.owasp_edition) fd.append("owasp_edition", params.owasp_edition);
    fd.append("use_ai_assistance", String(params.use_ai_assistance));
    return apiFetch<any>("/api/poc/analyze", { method: "POST", body: fd });
  },
  recalculate: (payload: {
    assessment_category: string;
    testing_methodology: string;
    findings: FindingItem[];
    owasp_summary?: OwaspCategorySummary[];
    owasp_edition?: string;
    preserve_manual_order?: boolean;
  }) => apiFetch<any>("/api/poc/recalculate", { method: "POST", body: JSON.stringify(payload) }),
  generateReport: (payload: {
    metadata: ReportMetadataInput;
    findings: FindingItem[];
    owasp_summary: OwaspCategorySummary[];
    approved: boolean;
  }) => apiFetch<any>("/api/reports/generate", { method: "POST", body: JSON.stringify(payload) }),
  listReports: () => apiFetch<GeneratedReportRecord[]>("/api/reports"),
  getReportDetail: (id: number) => apiFetch<any>(`/api/reports/${id}`),
  deleteReport: (id: number) => apiFetch<any>(`/api/reports/${id}`, { method: "DELETE" }),
  getOwaspCatalogs: () => apiFetch<any>("/api/owasp/catalogs"),
  listLibrary: () => apiFetch<any[]>("/api/library"),
  createLibraryItem: (payload: any) =>
    apiFetch<any>("/api/library", { method: "POST", body: JSON.stringify(payload) }),
  updateLibraryItem: (id: number, payload: any) =>
    apiFetch<any>(`/api/library/${id}`, { method: "PUT", body: JSON.stringify(payload) }),
  deleteLibraryItem: (id: number) => apiFetch<any>(`/api/library/${id}`, { method: "DELETE" }),
  compareReports: (baseline_report_id: number, current_report_id: number) =>
    apiFetch<any>("/api/comparison", {
      method: "POST",
      body: JSON.stringify({ baseline_report_id, current_report_id }),
    }),
  getSettings: () => apiFetch<any>("/api/settings"),
  updateSettings: (payload: any) =>
    apiFetch<any>("/api/settings", { method: "PUT", body: JSON.stringify(payload) }),
  getAuditLogs: () => apiFetch<any[]>("/api/settings/audit-logs"),
  cleanupUploads: () => apiFetch<any>("/api/settings/cleanup-uploads", { method: "POST" }),
};
