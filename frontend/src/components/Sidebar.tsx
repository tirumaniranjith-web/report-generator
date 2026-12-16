import React from "react";
import {
  LayoutDashboard,
  FilePlus2,
  Files,
  BookOpen,
  ShieldCheck,
  FileCode2,
  GitCompare,
  Settings,
  Shield,
  LogOut,
} from "lucide-react";
import { UserSession } from "../types";

export type NavPage =
  | "dashboard"
  | "create"
  | "reports"
  | "library"
  | "owasp"
  | "templates"
  | "comparison"
  | "settings";

const MENU_ITEMS: Array<{ id: NavPage; label: string; icon: React.FC<{ className?: string }> }> = [
  { id: "dashboard", label: "Dashboard", icon: LayoutDashboard },
  { id: "create", label: "Create New Report", icon: FilePlus2 },
  { id: "reports", label: "Generated Reports", icon: Files },
  { id: "library", label: "Vulnerability Library", icon: BookOpen },
  { id: "owasp", label: "OWASP Assessment", icon: ShieldCheck },
  { id: "templates", label: "Template Management", icon: FileCode2 },
  { id: "comparison", label: "Report Comparison", icon: GitCompare },
  { id: "settings", label: "Settings", icon: Settings },
];

interface Props {
  active: NavPage;
  onSelect: (page: NavPage) => void;
  session: UserSession;
  onLogout: () => void;
}

export const Sidebar: React.FC<Props> = ({ active, onSelect, session, onLogout }) => {
  return (
    <aside className="w-64 shrink-0 bg-slate-900 border-r border-slate-800 flex flex-col min-h-screen">
      <div className="p-5 border-b border-slate-800 flex items-center gap-3">
        <div className="h-10 w-10 rounded-xl bg-sky-500/15 border border-sky-400/30 flex items-center justify-center">
          <Shield className="w-5 h-5 text-sky-400" />
        </div>
        <div>
          <div className="font-bold text-sm text-white leading-tight">VAPT Report Generator</div>
          <div className="text-[11px] font-medium text-sky-400 tracking-wide">CERT-In Edition</div>
        </div>
      </div>

      <nav className="flex-1 p-3 space-y-1">
        {MENU_ITEMS.map((item) => {
          const Icon = item.icon;
          const isActive = active === item.id;
          return (
            <button
              key={item.id}
              onClick={() => onSelect(item.id)}
              className={`w-full flex items-center gap-3 px-3.5 py-2.5 rounded-lg text-sm font-medium transition-colors ${
                isActive
                  ? "bg-sky-500/15 text-sky-300 border border-sky-500/30"
                  : "text-slate-400 hover:text-slate-100 hover:bg-slate-800/70"
              }`}
            >
              <Icon className={`w-4 h-4 ${isActive ? "text-sky-400" : "text-slate-500"}`} />
              <span>{item.label}</span>
            </button>
          );
        })}
      </nav>

      <div className="p-4 border-t border-slate-800 bg-slate-900/80">
        <div className="flex items-center justify-between gap-2">
          <div className="min-w-0">
            <div className="text-xs font-semibold text-slate-200 truncate">{session.full_name}</div>
            <div className="text-[11px] text-slate-400 uppercase tracking-wider">{session.role}</div>
          </div>
          <button
            onClick={onLogout}
            title="Sign Out"
            className="p-2 rounded-lg text-slate-400 hover:text-red-300 hover:bg-slate-800 transition-colors"
          >
            <LogOut className="w-4 h-4" />
          </button>
        </div>
      </div>
    </aside>
  );
};
