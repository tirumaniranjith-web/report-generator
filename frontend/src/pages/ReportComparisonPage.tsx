import React, { useEffect, useState } from "react";
import { GitCompare } from "lucide-react";
import { api } from "../api/client";
import { GeneratedReportRecord } from "../types";
import { SeverityBadge } from "../components/SeverityBadge";

export const ReportComparisonPage: React.FC = () => {
  const [reports, setReports] = useState<GeneratedReportRecord[]>([]);
  const [baselineId, setBaselineId] = useState<number>(0);
  const [currentId, setCurrentId] = useState<number>(0);
  const [result, setResult] = useState<any>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    api
      .listReports()
      .then((list) => {
        setReports(list);
        if (list.length >= 2) {
          setBaselineId(list[1].id);
          setCurrentId(list[0].id);
        }
      })
      .catch((e) => setError(e.message));
  }, []);

  const handleCompare = async () => {
    setError("");
    try {
      const res = await api.compareReports(baselineId, currentId);
      setResult(res);
    } catch (e: any) {
      setError(e.message);
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-white">Report Comparison</h1>
        <p className="text-sm text-slate-400">
          Compare baseline vs current assessment reports. Findings absent without reassessment evidence are flagged rather than auto-closed.
        </p>
      </div>

      {error && <div className="p-3 rounded-lg bg-red-950/50 border border-red-700 text-red-200 text-sm">{error}</div>}

      <div className="bg-slate-900 border border-slate-800 rounded-xl p-5 grid grid-cols-1 md:grid-cols-3 gap-4 items-end">
        <div>
          <label className="block text-xs text-slate-400 mb-1">Baseline Report</label>
          <select
            value={baselineId}
            onChange={(e) => setBaselineId(Number(e.target.value))}
            className="w-full px-3 py-2 rounded-lg bg-slate-950 border border-slate-700 text-sm text-white"
          >
            <option value={0}>Select Baseline Report...</option>
            {reports.map((r) => (
              <option key={r.id} value={r.id}>
                {r.customer_name} – {r.application_name} ({r.report_date}) [{r.report_code}]
              </option>
            ))}
          </select>
        </div>
        <div>
          <label className="block text-xs text-slate-400 mb-1">Current Report</label>
          <select
            value={currentId}
            onChange={(e) => setCurrentId(Number(e.target.value))}
            className="w-full px-3 py-2 rounded-lg bg-slate-950 border border-slate-700 text-sm text-white"
          >
            <option value={0}>Select Current Report...</option>
            {reports.map((r) => (
              <option key={r.id} value={r.id}>
                {r.customer_name} – {r.application_name} ({r.report_date}) [{r.report_code}]
              </option>
            ))}
          </select>
        </div>
        <button
          onClick={handleCompare}
          disabled={!baselineId || !currentId}
          className="px-4 py-2 rounded-xl bg-sky-600 hover:bg-sky-500 disabled:opacity-40 text-white text-sm font-semibold flex items-center justify-center gap-2"
        >
          <GitCompare className="w-4 h-4" /> Compare Reports
        </button>
      </div>

      {result && (
        <div className="space-y-4">
          <div className="grid grid-cols-2 sm:grid-cols-5 gap-3">
            <div className="bg-slate-900 border border-slate-800 rounded-xl p-4">
              <div className="text-xs text-slate-400">Newly Discovered</div>
              <div className="text-2xl font-bold text-red-400">{result.summary.newly_discovered}</div>
            </div>
            <div className="bg-slate-900 border border-slate-800 rounded-xl p-4">
              <div className="text-xs text-slate-400">Remaining</div>
              <div className="text-2xl font-bold text-amber-400">{result.summary.remaining}</div>
            </div>
            <div className="bg-slate-900 border border-slate-800 rounded-xl p-4">
              <div className="text-xs text-slate-400">Closed / Absent</div>
              <div className="text-2xl font-bold text-emerald-400">{result.summary.absent_or_closed}</div>
            </div>
            <div className="bg-slate-900 border border-slate-800 rounded-xl p-4">
              <div className="text-xs text-slate-400">Severity Changes</div>
              <div className="text-2xl font-bold text-sky-400">{result.summary.severity_changes}</div>
            </div>
            <div className="bg-slate-900 border border-slate-800 rounded-xl p-4">
              <div className="text-xs text-slate-400">OWASP Changes</div>
              <div className="text-2xl font-bold text-purple-400">{result.summary.owasp_changes}</div>
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div className="bg-slate-900 border border-slate-800 rounded-xl p-5 space-y-2">
              <h3 className="text-sm font-semibold text-white">Newly Discovered Vulnerabilities</h3>
              {result.newly_discovered.length === 0 ? (
                <div className="text-xs text-slate-400">None</div>
              ) : (
                result.newly_discovered.map((f: any, i: number) => (
                  <div key={i} className="p-2.5 rounded-lg bg-slate-950 border border-slate-800 flex items-center justify-between text-xs">
                    <span className="text-slate-200">{f.title}</span>
                    <SeverityBadge severity={f.severity} />
                  </div>
                ))
              )}
            </div>
            <div className="bg-slate-900 border border-slate-800 rounded-xl p-5 space-y-2">
              <h3 className="text-sm font-semibold text-white">Closed / Not Observed in Current POC</h3>
              {result.closed_or_absent.length === 0 ? (
                <div className="text-xs text-slate-400">None</div>
              ) : (
                result.closed_or_absent.map((f: any, i: number) => (
                  <div key={i} className="p-2.5 rounded-lg bg-slate-950 border border-slate-800 text-xs space-y-1">
                    <div className="flex items-center justify-between">
                      <span className="text-slate-200 font-medium">{f.title}</span>
                      <SeverityBadge severity={f.previous_severity} />
                    </div>
                    <div className="text-amber-300">{f.closure_status}</div>
                  </div>
                ))
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
