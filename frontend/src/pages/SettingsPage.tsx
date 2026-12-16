import React, { useEffect, useState } from "react";
import { Shield, Trash2, Save } from "lucide-react";
import { api } from "../api/client";
import { UserSession } from "../types";

interface Props {
  session: UserSession;
}

export const SettingsPage: React.FC<Props> = ({ session }) => {
  const [cfg, setCfg] = useState<any>(null);
  const [auditLogs, setAuditLogs] = useState<any[]>([]);
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");

  const isAdmin = session.role === "admin";

  useEffect(() => {
    api.getSettings().then(setCfg).catch((e) => setErr(e.message));
    if (session.role === "admin" || session.role === "reviewer") {
      api.getAuditLogs().then(setAuditLogs).catch(() => {});
    }
  }, [session.role]);

  const handleSave = async () => {
    setMsg("");
    setErr("");
    try {
      await api.updateSettings(cfg);
      setMsg("Settings saved cleanly.");
    } catch (e: any) {
      setErr(e.message);
    }
  };

  const handleCleanup = async () => {
    setMsg("");
    try {
      const res = await api.cleanupUploads();
      setMsg(`Cleaned up ${res.removed_files} temporary uploaded file(s).`);
    } catch (e: any) {
      setErr(e.message);
    }
  };

  if (!cfg) return <div className="p-6 text-slate-400">Loading settings...</div>;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-white">Platform &amp; Security Settings</h1>
        <p className="text-sm text-slate-400">
          OWASP taxonomy editions, optional AI assistance controls, storage security, and audit trail
        </p>
      </div>

      {msg && <div className="p-3 rounded-lg bg-emerald-950/50 border border-emerald-700 text-emerald-200 text-sm">{msg}</div>}
      {err && <div className="p-3 rounded-lg bg-red-950/50 border border-red-700 text-red-200 text-sm">{err}</div>}

      <div className="bg-slate-900 border border-slate-800 rounded-xl p-6 space-y-4">
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4 text-sm">
          <div>
            <label className="block text-xs text-slate-400 mb-1">Default Web OWASP Edition</label>
            <select
              disabled={!isAdmin}
              value={cfg.default_owasp_web_edition}
              onChange={(e) => setCfg({ ...cfg, default_owasp_web_edition: e.target.value })}
              className="w-full px-3 py-2 rounded-lg bg-slate-950 border border-slate-700 text-white"
            >
              <option value="2025">OWASP Top 10:2025</option>
              <option value="2021">OWASP Top 10:2021</option>
            </select>
          </div>
          <div>
            <label className="block text-xs text-slate-400 mb-1">Database Architecture</label>
            <input
              disabled
              value={cfg.database_backend}
              className="w-full px-3 py-2 rounded-lg bg-slate-950 border border-slate-800 text-slate-400"
            />
          </div>
          <div>
            <label className="block text-xs text-slate-400 mb-1">Max DOCX Upload Size</label>
            <input
              disabled
              value={`${cfg.max_upload_mb} MB (ZIP-bomb & XXE guarded)`}
              className="w-full px-3 py-2 rounded-lg bg-slate-950 border border-slate-800 text-slate-400"
            />
          </div>
        </div>

        <label className="flex items-center gap-3 p-3 rounded-lg bg-slate-950 border border-slate-800 text-sm text-slate-200">
          <input
            type="checkbox"
            disabled={!isAdmin}
            checked={Boolean(cfg.ai_enabled)}
            onChange={(e) => setCfg({ ...cfg, ai_enabled: e.target.checked })}
            className="accent-sky-500"
          />
          <span>
            Enable optional external AI assistance (offline deterministic KB engine always runs first; external AI is disabled by default)
          </span>
        </label>

        {isAdmin && (
          <div className="flex flex-wrap gap-3 pt-2">
            <button
              onClick={handleSave}
              className="px-4 py-2 rounded-lg bg-sky-600 hover:bg-sky-500 text-white text-sm font-semibold flex items-center gap-1.5"
            >
              <Save className="w-4 h-4" /> Save Configuration
            </button>
            <button
              onClick={handleCleanup}
              className="px-4 py-2 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-200 text-sm flex items-center gap-1.5 border border-slate-700"
            >
              <Trash2 className="w-4 h-4" /> Purge Temp Uploads
            </button>
          </div>
        )}
      </div>

      {auditLogs.length > 0 && (
        <div className="bg-slate-900 border border-slate-800 rounded-xl p-5 space-y-3">
          <div className="flex items-center gap-2">
            <Shield className="w-4 h-4 text-sky-400" />
            <h2 className="text-base font-semibold text-white">Security Audit Logs</h2>
          </div>
          <div className="max-h-72 overflow-y-auto divide-y divide-slate-800 text-xs">
            {auditLogs.map((l) => (
              <div key={l.id} className="py-2 flex items-center justify-between gap-4">
                <div>
                  <span className="font-semibold text-sky-300">{l.action}</span> ·{" "}
                  <span className="text-slate-300">{l.details}</span>
                </div>
                <div className="text-slate-500 shrink-0">
                  {l.username} · {l.created_at.slice(0, 19).replace("T", " ")}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
};
