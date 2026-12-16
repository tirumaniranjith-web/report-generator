import React, { useState } from "react";
import { Shield, Lock, UserCheck } from "lucide-react";
import { api } from "../api/client";
import { UserSession } from "../types";

interface Props {
  onSuccess: (session: UserSession) => void;
}

export const LoginScreen: React.FC<Props> = ({ onSuccess }) => {
  const [username, setUsername] = useState("admin");
  const [password, setPassword] = useState("Admin@CERTIN2026");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
      const res = await api.login(username, password);
      onSuccess(res);
    } catch (err: any) {
      setError(err.message || "Authentication failed");
    } finally {
      setLoading(false);
    }
  };

  const quickFill = (u: string, p: string) => {
    setUsername(u);
    setPassword(p);
  };

  return (
    <div className="min-h-screen bg-slate-950 flex items-center justify-center p-6">
      <div className="w-full max-w-md bg-slate-900 border border-slate-800 rounded-2xl p-8 shadow-2xl">
        <div className="flex items-center gap-3 mb-6">
          <div className="h-12 w-12 rounded-xl bg-sky-500/15 border border-sky-400/30 flex items-center justify-center">
            <Shield className="w-6 h-6 text-sky-400" />
          </div>
          <div>
            <h1 className="text-xl font-bold text-white">VAPT Report Generator</h1>
            <p className="text-xs text-sky-400 font-medium">CERT-In Report Automation Platform</p>
          </div>
        </div>

        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label className="block text-xs font-medium text-slate-300 mb-1.5">Username</label>
            <input
              type="text"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              className="w-full px-3.5 py-2.5 rounded-lg bg-slate-950 border border-slate-700 text-slate-100 text-sm focus:outline-none focus:border-sky-500"
              required
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-300 mb-1.5">Password</label>
            <input
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="w-full px-3.5 py-2.5 rounded-lg bg-slate-950 border border-slate-700 text-slate-100 text-sm focus:outline-none focus:border-sky-500"
              required
            />
          </div>

          {error && (
            <div className="p-3 rounded-lg bg-red-950/60 border border-red-500/40 text-red-200 text-xs">
              {error}
            </div>
          )}

          <button
            type="submit"
            disabled={loading}
            className="w-full py-2.5 px-4 rounded-lg bg-sky-600 hover:bg-sky-500 disabled:opacity-60 text-white font-semibold text-sm flex items-center justify-center gap-2 transition-colors"
          >
            <Lock className="w-4 h-4" />
            {loading ? "Signing in..." : "Sign In Securely"}
          </button>
        </form>

        <div className="mt-6 pt-5 border-t border-slate-800">
          <div className="text-xs text-slate-400 mb-2.5 flex items-center gap-1.5">
            <UserCheck className="w-3.5 h-3.5 text-sky-400" />
            Role Presets (RBAC Enabled):
          </div>
          <div className="grid grid-cols-3 gap-2">
            <button
              type="button"
              onClick={() => quickFill("admin", "Admin@CERTIN2026")}
              className="px-2.5 py-1.5 rounded-md bg-slate-800 hover:bg-slate-700 text-xs text-slate-200 border border-slate-700"
            >
              Admin
            </button>
            <button
              type="button"
              onClick={() => quickFill("analyst", "Analyst@CERTIN2026")}
              className="px-2.5 py-1.5 rounded-md bg-slate-800 hover:bg-slate-700 text-xs text-slate-200 border border-slate-700"
            >
              Analyst
            </button>
            <button
              type="button"
              onClick={() => quickFill("reviewer", "Reviewer@CERTIN2026")}
              className="px-2.5 py-1.5 rounded-md bg-slate-800 hover:bg-slate-700 text-xs text-slate-200 border border-slate-700"
            >
              Reviewer
            </button>
          </div>
        </div>
      </div>
    </div>
  );
};
