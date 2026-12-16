import React, { useEffect, useState } from "react";
import { ShieldCheck } from "lucide-react";
import { api } from "../api/client";

export const OwaspAssessmentPage: React.FC = () => {
  const [catalogs, setCatalogs] = useState<any>(null);
  const [selectedCategory, setSelectedCategory] = useState("Web Application Security Testing");
  const [selectedEdition, setSelectedEdition] = useState("2025");

  useEffect(() => {
    api.getOwaspCatalogs().then(setCatalogs).catch(() => {});
  }, []);

  if (!catalogs) return <div className="p-6 text-slate-400">Loading OWASP catalogs...</div>;

  const editions = Object.keys(catalogs[selectedCategory]?.editions || {});
  const activeEdition = editions.includes(selectedEdition) ? selectedEdition : editions[0];
  const block = catalogs[selectedCategory]?.editions?.[activeEdition];

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-white">OWASP Assessment Knowledge Base</h1>
        <p className="text-sm text-slate-400">
          Dedicated Web, Mobile (MASVS/MASTG), and API Security Top 10 mapping rules — isolated per assessment category
        </p>
      </div>

      <div className="flex flex-wrap gap-3">
        {Object.keys(catalogs).map((cat) => (
          <button
            key={cat}
            onClick={() => {
              setSelectedCategory(cat);
              const eds = Object.keys(catalogs[cat].editions);
              setSelectedEdition(eds[0]);
            }}
            className={`px-4 py-2 rounded-xl text-sm font-semibold border transition-colors ${
              selectedCategory === cat
                ? "bg-sky-500/15 border-sky-500/50 text-sky-300"
                : "bg-slate-900 border-slate-800 text-slate-400 hover:text-white"
            }`}
          >
            {cat}
          </button>
        ))}
      </div>

      <div className="flex items-center gap-2">
        <span className="text-xs text-slate-400 uppercase font-semibold">Edition:</span>
        {editions.map((ed) => (
          <button
            key={ed}
            onClick={() => setSelectedEdition(ed)}
            className={`px-3 py-1 rounded-lg text-xs font-semibold ${
              activeEdition === ed ? "bg-sky-600 text-white" : "bg-slate-800 text-slate-300"
            }`}
          >
            {ed}
          </button>
        ))}
      </div>

      <div className="bg-slate-900 border border-slate-800 rounded-xl overflow-hidden">
        <div className="p-4 border-b border-slate-800 flex items-center gap-2">
          <ShieldCheck className="w-4 h-4 text-sky-400" />
          <span className="font-semibold text-white">{block?.table_title}</span>
        </div>
        <div className="divide-y divide-slate-800">
          {block?.categories?.map((c: any) => (
            <div key={c.code} className="p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-2">
              <div>
                <div className="text-sm font-semibold text-white">
                  {c.number}. {c.code} – {c.name}
                </div>
                <div className="text-xs text-slate-400 mt-0.5">
                  Guide Reference: {c.wstg} · Keywords: {c.keywords.slice(0, 6).join(", ")}
                </div>
              </div>
              <span className="text-xs px-2.5 py-1 rounded-full bg-slate-800 text-slate-300 border border-slate-700 self-start">
                Default: Not Tested
              </span>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
};
