import React from "react";

const STYLES: Record<string, string> = {
  Critical: "bg-red-900/60 text-red-200 border-red-500/50",
  High: "bg-orange-900/50 text-orange-200 border-orange-500/50",
  Medium: "bg-amber-900/50 text-amber-200 border-amber-500/50",
  Low: "bg-sky-900/50 text-sky-200 border-sky-500/50",
  Informational: "bg-purple-900/50 text-purple-200 border-purple-500/50",
};

export const SeverityBadge: React.FC<{ severity?: string | null }> = ({ severity }) => {
  const label = severity || "Missing";
  const cls = STYLES[label] || "bg-slate-800 text-slate-300 border-slate-600";
  return (
    <span className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-semibold border ${cls}`}>
      {label}
    </span>
  );
};
