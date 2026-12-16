import React, { useEffect, useState } from "react";
import { Upload, Eye, RotateCcw, Download, CheckCircle2, AlertTriangle, X } from "lucide-react";
import { api, downloadProtectedFile } from "../api/client";
import { TemplateItem, UserSession } from "../types";

interface Props {
  session: UserSession;
}

export const TemplateManagementPage: React.FC<Props> = ({ session }) => {
  const [templates, setTemplates] = useState<TemplateItem[]>([]);
  const [previewData, setPreviewData] = useState<any>(null);
  const [replacingKey, setReplacingKey] = useState<string | null>(null);
  const [stripLogos, setStripLogos] = useState(true);
  const [notes, setNotes] = useState("");
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  const isAdmin = session.role === "admin";

  const load = () => {
    api.listTemplates().then(setTemplates).catch((e) => setError(e.message));
  };

  useEffect(() => {
    load();
  }, []);

  const handlePreview = async (key: string) => {
    setError("");
    try {
      const data = await api.previewTemplate(key);
      setPreviewData(data);
    } catch (e: any) {
      setError(e.message);
    }
  };

  const handleReplace = async (key: string, file: File | undefined) => {
    if (!file) return;
    setError("");
    setMessage("");
    setReplacingKey(key);
    try {
      const updated = await api.replaceTemplate(key, file, stripLogos, notes);
      setMessage(`Updated ${updated.filename} to v${updated.version} successfully without affecting other templates.`);
      setNotes("");
      load();
    } catch (e: any) {
      setError(e.message);
    } finally {
      setReplacingKey(null);
    }
  };

  const handleRecover = async (key: string, versionId: number) => {
    setError("");
    try {
      const restored = await api.recoverTemplateVersion(key, versionId);
      setMessage(`Restored ${restored.filename} to v${restored.version}.`);
      handlePreview(key);
      load();
    } catch (e: any) {
      setError(e.message);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-white">CERT-In Template Management</h1>
          <p className="text-sm text-slate-400">
            Centralized 6-template library. Replacing one template never modifies the other five.
          </p>
        </div>
        {!isAdmin && (
          <div className="px-3 py-1.5 rounded-lg bg-amber-950/50 border border-amber-600/40 text-amber-200 text-xs">
            Read-only view · Administrator role required to upload or replace templates
          </div>
        )}
      </div>

      {isAdmin && (
        <div className="bg-slate-900 border border-slate-800 rounded-xl p-4 flex flex-wrap items-center gap-4 text-xs">
          <label className="flex items-center gap-2 text-slate-200 cursor-pointer">
            <input
              type="checkbox"
              checked={stripLogos}
              onChange={(e) => setStripLogos(e.target.checked)}
              className="accent-sky-500"
            />
            Automatically strip customer/vendor header logos &amp; branding when uploading new sample templates
          </label>
          <input
            type="text"
            placeholder="Optional version notes..."
            value={notes}
            onChange={(e) => setNotes(e.target.value)}
            className="flex-1 min-w-[200px] px-3 py-1.5 rounded-lg bg-slate-950 border border-slate-700 text-white"
          />
        </div>
      )}

      {message && (
        <div className="p-3 rounded-xl bg-emerald-950/50 border border-emerald-600/40 text-emerald-200 text-sm">
          {message}
        </div>
      )}
      {error && (
        <div className="p-3 rounded-xl bg-red-950/50 border border-red-600/40 text-red-200 text-sm">{error}</div>
      )}

      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
        {templates.map((t) => (
          <div key={t.template_key} className="bg-slate-900 border border-slate-800 rounded-xl p-5 flex flex-col justify-between gap-4">
            <div className="space-y-2">
              <div className="flex items-center justify-between gap-2">
                <span className="text-xs font-semibold text-sky-400 uppercase">{t.testing_methodology}</span>
                {t.is_available ? (
                  <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-emerald-950/70 text-emerald-300 text-[11px] font-semibold">
                    <CheckCircle2 className="w-3 h-3" /> Available
                  </span>
                ) : (
                  <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-red-950/70 text-red-300 text-[11px] font-semibold">
                    <AlertTriangle className="w-3 h-3" /> Missing
                  </span>
                )}
              </div>
              <div className="font-semibold text-white">{t.display_name}</div>
              <div className="text-xs font-mono text-slate-400">{t.filename}</div>
              <div className="text-xs text-slate-400">
                Category: {t.assessment_category.replace(" Security Testing", "")} · Version: v{t.version}
              </div>
              <div className="text-[11px] text-slate-500">
                {t.is_custom ? "Custom Uploaded Template" : "Clean CERT-In Starter Template"} · Updated{" "}
                {t.updated_at ? t.updated_at.slice(0, 10) : ""}
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-2 pt-2 border-t border-slate-800">
              <button
                onClick={() => handlePreview(t.template_key)}
                className="px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs text-slate-200 flex items-center gap-1"
              >
                <Eye className="w-3.5 h-3.5" /> Preview
              </button>
              <button
                onClick={() => downloadProtectedFile(`/api/templates/${t.template_key}/download`, t.filename)}
                className="px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs text-slate-200 flex items-center gap-1"
              >
                <Download className="w-3.5 h-3.5" /> Download
              </button>
              {isAdmin && (
                <label className="px-3 py-1.5 rounded-lg bg-sky-600 hover:bg-sky-500 text-white text-xs font-semibold flex items-center gap-1 cursor-pointer">
                  <Upload className="w-3.5 h-3.5" />
                  {replacingKey === t.template_key ? "Uploading..." : "Replace"}
                  <input
                    type="file"
                    accept=".docx"
                    className="hidden"
                    onChange={(e) => handleReplace(t.template_key, e.target.files?.[0])}
                  />
                </label>
              )}
            </div>
          </div>
        ))}
      </div>

      {previewData && (
        <div className="fixed inset-0 bg-black/75 flex items-center justify-center p-4 z-50">
          <div className="bg-slate-900 border border-slate-700 rounded-2xl max-w-3xl w-full p-6 space-y-4 max-h-[88vh] overflow-y-auto">
            <div className="flex items-center justify-between">
              <div>
                <h3 className="text-lg font-bold text-white">{previewData.display_name}</h3>
                <div className="text-xs text-slate-400">
                  {previewData.filename} · v{previewData.version} · {previewData.preview?.tables_count} tables ·{" "}
                  {previewData.preview?.header_logo_count} header logos
                </div>
              </div>
              <button onClick={() => setPreviewData(null)} className="text-slate-400 hover:text-white">
                <X className="w-5 h-5" />
              </button>
            </div>

            <div>
              <div className="text-xs font-semibold text-sky-400 uppercase mb-2">Version History &amp; Recovery</div>
              <div className="space-y-2">
                {previewData.versions?.map((v: any) => (
                  <div
                    key={v.id}
                    className="flex items-center justify-between p-2.5 rounded-lg bg-slate-950 border border-slate-800 text-xs"
                  >
                    <div>
                      <span className="font-semibold text-white">v{v.version}</span> ·{" "}
                      <span className="text-slate-400">{v.notes}</span> ({v.uploaded_by})
                    </div>
                    {isAdmin && (
                      <button
                        onClick={() => handleRecover(previewData.template_key, v.id)}
                        className="px-2.5 py-1 rounded bg-slate-800 hover:bg-sky-700 text-sky-300 flex items-center gap-1"
                      >
                        <RotateCcw className="w-3 h-3" /> Restore
                      </button>
                    )}
                  </div>
                ))}
              </div>
            </div>

            <div>
              <div className="text-xs font-semibold text-sky-400 uppercase mb-2">Detected Sections</div>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-1.5 text-xs">
                {previewData.preview?.headings?.map((h: any, idx: number) => (
                  <div key={idx} className="px-2.5 py-1.5 rounded bg-slate-950 border border-slate-800 text-slate-300 truncate">
                    {h.text}
                  </div>
                ))}
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
