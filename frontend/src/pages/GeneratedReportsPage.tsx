import React, { useEffect, useState } from "react";
import { Download, Trash2, Eye, CheckCircle2, AlertTriangle, X } from "lucide-react";
import { api, downloadProtectedFile } from "../api/client";
import { GeneratedReportRecord } from "../types";
import { SeverityBadge } from "../components/SeverityBadge";

export const GeneratedReportsPage: React.FC = () => {
  const [reports, setReports] = useState<GeneratedReportRecord[]>([]);
  const [selected, setSelected] = useState<any>(null);
  const [error, setError] = useState("");

  const load = () => {
    api.listReports().then(setReports).catch((e) => setError(e.message));
  };

  useEffect(() => {
    load();
  }, []);

  const openDetail = async (id: number) => {
    try {
      const detail = await api.getReportDetail(id);
      setSelected(detail);
    } catch (e: any) {
      setError(e.message);
    }
  };

  const handleDelete = async (id: number) => {
    try {
      await api.deleteReport(id);
      load();
    } catch (e: any) {
      setError(e.message);
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-white">Generated CERT-In Reports</h1>
        <p className="text-sm text-slate-400">
          Download final DOCX, PDF, Vulnerability Summary XLSX, and OWASP Summary XLSX packages
        </p>
      </div>

      {error && <div className="p-3 rounded-lg bg-red-950/50 border border-red-700/40 text-red-200 text-sm">{error}</div>}

      <div className="bg-slate-900 border border-slate-800 rounded-xl overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-sm text-left">
            <thead className="bg-slate-950 text-xs text-slate-400 uppercase">
              <tr>
                <th className="px-4 py-3">Report Code / File</th>
                <th className="px-4 py-3">Customer &amp; App</th>
                <th className="px-4 py-3">Category / Method</th>
                <th className="px-4 py-3">Severity</th>
                <th className="px-4 py-3">QA Score</th>
                <th className="px-4 py-3">Exports</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800">
              {reports.length === 0 ? (
                <tr>
                  <td colSpan={6} className="px-4 py-10 text-center text-slate-400">
                    No generated reports yet.
                  </td>
                </tr>
              ) : (
                reports.map((r) => (
                  <tr key={r.id} className="hover:bg-slate-800/30">
                    <td className="px-4 py-3">
                      <div className="font-mono text-xs text-sky-400">{r.report_code}</div>
                      <div className="text-xs text-slate-300 truncate max-w-[230px]">{r.docx_filename}</div>
                    </td>
                    <td className="px-4 py-3">
                      <div className="font-semibold text-white">{r.customer_name}</div>
                      <div className="text-xs text-slate-400">{r.application_name}</div>
                    </td>
                    <td className="px-4 py-3 text-xs text-slate-300">
                      <div>{r.assessment_category.replace(" Security Testing", "")}</div>
                      <div className="text-slate-400">{r.testing_methodology}</div>
                    </td>
                    <td className="px-4 py-3">
                      <div className="flex items-center gap-2">
                        <SeverityBadge severity={r.severity_stats?.overall_risk} />
                        <span className="text-xs text-slate-400">({r.severity_stats?.total ?? 0})</span>
                      </div>
                    </td>
                    <td className="px-4 py-3">
                      <span
                        className={`inline-flex items-center gap-1 text-xs font-semibold ${
                          r.qa_result?.passed ? "text-emerald-400" : "text-amber-400"
                        }`}
                      >
                        {r.qa_result?.passed ? <CheckCircle2 className="w-3.5 h-3.5" /> : <AlertTriangle className="w-3.5 h-3.5" />}
                        {r.qa_result?.readiness_score ?? 0}%
                      </span>
                    </td>
                    <td className="px-4 py-3">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <button
                          onClick={() => downloadProtectedFile(`/api/reports/${r.id}/download/docx`, r.docx_filename)}
                          className="px-2 py-1 rounded bg-sky-600 hover:bg-sky-500 text-white text-xs font-medium flex items-center gap-1"
                        >
                          <Download className="w-3 h-3" /> DOCX
                        </button>
                        <button
                          onClick={() =>
                            downloadProtectedFile(
                              `/api/reports/${r.id}/download/pdf`,
                              r.docx_filename.replace(/\.docx$/i, ".pdf")
                            )
                          }
                          className="px-2 py-1 rounded bg-slate-800 hover:bg-slate-700 text-slate-200 text-xs"
                        >
                          PDF
                        </button>
                        <button
                          onClick={() =>
                            downloadProtectedFile(
                              `/api/reports/${r.id}/download/summary_xlsx`,
                              r.docx_filename.replace(/\.docx$/i, "_Vulnerability_Summary.xlsx")
                            )
                          }
                          className="px-2 py-1 rounded bg-slate-800 hover:bg-slate-700 text-slate-200 text-xs"
                        >
                          Vuln XLSX
                        </button>
                        <button
                          onClick={() =>
                            downloadProtectedFile(
                              `/api/reports/${r.id}/download/owasp_xlsx`,
                              r.docx_filename.replace(/\.docx$/i, "_OWASP_Summary.xlsx")
                            )
                          }
                          className="px-2 py-1 rounded bg-slate-800 hover:bg-slate-700 text-slate-200 text-xs"
                        >
                          OWASP XLSX
                        </button>
                        <button
                          onClick={() => openDetail(r.id)}
                          title="Preview Summary"
                          className="p-1.5 rounded bg-slate-800 hover:bg-slate-700 text-sky-300"
                        >
                          <Eye className="w-3.5 h-3.5" />
                        </button>
                        <button
                          onClick={() => handleDelete(r.id)}
                          title="Delete"
                          className="p-1.5 rounded bg-slate-800 hover:bg-red-900 text-red-300"
                        >
                          <Trash2 className="w-3.5 h-3.5" />
                        </button>
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      {selected && (
        <div className="fixed inset-0 bg-black/75 flex items-center justify-center p-4 z-50">
          <div className="bg-slate-900 border border-slate-700 rounded-2xl max-w-3xl w-full p-6 space-y-4 max-h-[88vh] overflow-y-auto">
            <div className="flex items-center justify-between">
              <div>
                <h3 className="text-lg font-bold text-white">
                  {selected.customer_name} – {selected.application_name}
                </h3>
                <div className="text-xs text-slate-400">
                  {selected.assessment_category} ({selected.testing_methodology}) · Template: {selected.template_key} v
                  {selected.template_version}
                </div>
              </div>
              <button onClick={() => setSelected(null)} className="text-slate-400 hover:text-white">
                <X className="w-5 h-5" />
              </button>
            </div>
            <div className="space-y-2">
              <div className="text-xs font-semibold text-sky-400 uppercase">Findings ({selected.findings?.length ?? 0})</div>
              {selected.findings?.map((f: any) => (
                <div key={f.finding_id} className="p-3 rounded-lg bg-slate-950 border border-slate-800 text-xs space-y-1">
                  <div className="flex items-center justify-between">
                    <span className="font-semibold text-white">
                      {f.serial_number}. {f.title}
                    </span>
                    <SeverityBadge severity={f.severity} />
                  </div>
                  <div className="text-slate-400">{f.observation}</div>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
