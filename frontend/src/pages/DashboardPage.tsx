import React, { useEffect, useState } from "react";
import {
  FileCheck2,
  ShieldAlert,
  Globe,
  Smartphone,
  Webhook,
  Box,
  Layers,
  FilePlus2,
  Activity,
} from "lucide-react";
import { api } from "../api/client";
import { DashboardStats } from "../types";
import { NavPage } from "../components/Sidebar";

interface Props {
  onNavigate: (page: NavPage) => void;
}

export const DashboardPage: React.FC<Props> = ({ onNavigate }) => {
  const [stats, setStats] = useState<DashboardStats | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    api
      .getDashboardStats()
      .then(setStats)
      .catch((e) => setError(e.message));
  }, []);

  if (error) {
    return <div className="p-6 text-red-300 bg-red-950/40 rounded-xl border border-red-800">{error}</div>;
  }

  if (!stats) {
    return <div className="p-8 text-slate-400">Loading AppSec metrics...</div>;
  }

  const sevCards = [
    { label: "Critical Findings", value: stats.critical_findings, color: "text-red-400", border: "border-red-500/30", bg: "bg-red-950/30" },
    { label: "High Findings", value: stats.high_findings, color: "text-orange-400", border: "border-orange-500/30", bg: "bg-orange-950/30" },
    { label: "Medium Findings", value: stats.medium_findings, color: "text-amber-400", border: "border-amber-500/30", bg: "bg-amber-950/30" },
    { label: "Low Findings", value: stats.low_findings, color: "text-sky-400", border: "border-sky-500/30", bg: "bg-sky-950/30" },
    { label: "Informational Findings", value: stats.informational_findings, color: "text-purple-400", border: "border-purple-500/30", bg: "bg-purple-950/30" },
  ];

  const categoryCards = [
    { label: "Web Assessment Reports", value: stats.web_reports, icon: Globe },
    { label: "Mobile Assessment Reports", value: stats.mobile_reports, icon: Smartphone },
    { label: "API Assessment Reports", value: stats.api_reports, icon: Webhook },
    { label: "Black Box Reports", value: stats.blackbox_reports, icon: Box },
    { label: "Grey Box Reports", value: stats.greybox_reports, icon: Layers },
    { label: "Mobile iOS Reports", value: stats.ios_reports ?? 0, icon: Smartphone },
    { label: "Mobile Android Reports", value: stats.android_reports ?? 0, icon: Smartphone },
  ];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-white">AppSec Reporting Overview</h1>
          <p className="text-sm text-slate-400">
            Automated VAPT reporting across Web, Mobile, and API assessments ({stats.templates_available}/{stats.templates_total} templates active)
          </p>
        </div>
        <button
          onClick={() => onNavigate("create")}
          className="px-4 py-2.5 rounded-xl bg-sky-600 hover:bg-sky-500 text-white text-sm font-semibold flex items-center gap-2 shadow-lg shadow-sky-900/30 transition-colors"
        >
          <FilePlus2 className="w-4 h-4" />
          Create New Report
        </button>
      </div>

      {/* Primary KPIs */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        <div className="bg-slate-900 border border-slate-800 rounded-xl p-5 flex items-center justify-between">
          <div>
            <div className="text-xs font-medium text-slate-400 uppercase tracking-wider">Total Reports Generated</div>
            <div className="text-3xl font-bold text-white mt-1">{stats.total_reports}</div>
          </div>
          <div className="h-12 w-12 rounded-xl bg-sky-500/15 border border-sky-400/20 flex items-center justify-center">
            <FileCheck2 className="w-6 h-6 text-sky-400" />
          </div>
        </div>
        <div className="bg-slate-900 border border-slate-800 rounded-xl p-5 flex items-center justify-between">
          <div>
            <div className="text-xs font-medium text-slate-400 uppercase tracking-wider">Total Vulnerabilities Reported</div>
            <div className="text-3xl font-bold text-white mt-1">{stats.total_vulnerabilities}</div>
          </div>
          <div className="h-12 w-12 rounded-xl bg-red-500/15 border border-red-400/20 flex items-center justify-center">
            <ShieldAlert className="w-6 h-6 text-red-400" />
          </div>
        </div>
      </div>

      {/* Severity KPIs */}
      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-4">
        {sevCards.map((c) => (
          <div key={c.label} className={`${c.bg} border ${c.border} rounded-xl p-4`}>
            <div className="text-xs font-medium text-slate-300">{c.label}</div>
            <div className={`text-2xl font-bold mt-1 ${c.color}`}>{c.value}</div>
          </div>
        ))}
      </div>

      {/* Assessment Category & Methodology Breakdown */}
      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-4">
        {categoryCards.map((c) => {
          const Icon = c.icon;
          return (
            <div key={c.label} className="bg-slate-900 border border-slate-800 rounded-xl p-4 flex items-center gap-3">
              <div className="p-2.5 rounded-lg bg-slate-800 text-sky-400">
                <Icon className="w-4 h-4" />
              </div>
              <div>
                <div className="text-xl font-bold text-white">{c.value}</div>
                <div className="text-xs text-slate-400">{c.label}</div>
              </div>
            </div>
          );
        })}
      </div>

      {/* Recent Reports & Audit Activity */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 bg-slate-900 border border-slate-800 rounded-xl p-5">
          <div className="flex items-center justify-between mb-4">
            <h2 className="text-base font-semibold text-white">Recent Generated Reports</h2>
            <button onClick={() => onNavigate("reports")} className="text-xs text-sky-400 hover:underline">
              View All
            </button>
          </div>
          {stats.recent_reports.length === 0 ? (
            <div className="text-sm text-slate-400 py-8 text-center">
              No reports generated yet. Launch the Report Wizard to process your first POC DOCX.
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-sm text-left">
                <thead className="text-xs text-slate-400 border-b border-slate-800">
                  <tr>
                    <th className="py-2 pr-3">Customer / App</th>
                    <th className="py-2 pr-3">Category</th>
                    <th className="py-2 pr-3">Method</th>
                    <th className="py-2 pr-3">Findings</th>
                    <th className="py-2">Date</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/70">
                  {stats.recent_reports.map((r) => (
                    <tr key={r.id} className="hover:bg-slate-800/40">
                      <td className="py-2.5 pr-3 font-medium text-slate-100">
                        {r.customer_name} – {r.application_name}
                      </td>
                      <td className="py-2.5 pr-3 text-slate-300 text-xs">{r.assessment_category.replace(" Security Testing", "")}</td>
                      <td className="py-2.5 pr-3 text-slate-300 text-xs">{r.testing_methodology}</td>
                      <td className="py-2.5 pr-3 text-xs font-semibold text-sky-300">
                        {r.severity_stats?.total ?? 0}
                      </td>
                      <td className="py-2.5 text-xs text-slate-400">{r.report_date}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>

        <div className="bg-slate-900 border border-slate-800 rounded-xl p-5">
          <div className="flex items-center gap-2 mb-4">
            <Activity className="w-4 h-4 text-sky-400" />
            <h2 className="text-base font-semibold text-white">Security Audit Log</h2>
          </div>
          <div className="space-y-2.5 max-h-72 overflow-y-auto pr-1">
            {stats.recent_activity.map((act) => (
              <div key={act.id} className="p-2.5 rounded-lg bg-slate-950/70 border border-slate-800 text-xs">
                <div className="flex items-center justify-between text-slate-300 font-medium">
                  <span>{act.action}</span>
                  <span className="text-slate-500">{act.username}</span>
                </div>
                <div className="text-slate-400 mt-0.5 truncate">{act.details}</div>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
};
