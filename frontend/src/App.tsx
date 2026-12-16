import React, { useState } from "react";
import { UserSession } from "./types";
import { NavPage, Sidebar } from "./components/Sidebar";
import { DashboardPage } from "./pages/DashboardPage";
import { CreateReportWizardPage } from "./pages/CreateReportWizardPage";
import { GeneratedReportsPage } from "./pages/GeneratedReportsPage";
import { VulnerabilityLibraryPage } from "./pages/VulnerabilityLibraryPage";
import { OwaspAssessmentPage } from "./pages/OwaspAssessmentPage";
import { TemplateManagementPage } from "./pages/TemplateManagementPage";
import { ReportComparisonPage } from "./pages/ReportComparisonPage";
import { SettingsPage } from "./pages/SettingsPage";

const DIRECT_WORKSPACE_SESSION: UserSession = {
  access_token: "",
  username: "admin",
  full_name: "CERT-In Workspace",
  role: "admin",
};

export function App() {
  const [page, setPage] = useState<NavPage>("dashboard");

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 flex">
      <Sidebar active={page} onSelect={setPage} session={DIRECT_WORKSPACE_SESSION} />
      <main className="flex-1 min-w-0 p-6 lg:p-8 overflow-y-auto">
        <div className="max-w-7xl mx-auto">
          {page === "dashboard" && <DashboardPage onNavigate={setPage} />}
          {page === "create" && <CreateReportWizardPage />}
          {page === "reports" && <GeneratedReportsPage />}
          {page === "library" && <VulnerabilityLibraryPage />}
          {page === "owasp" && <OwaspAssessmentPage />}
          {page === "templates" && <TemplateManagementPage session={DIRECT_WORKSPACE_SESSION} />}
          {page === "comparison" && <ReportComparisonPage />}
          {page === "settings" && <SettingsPage session={DIRECT_WORKSPACE_SESSION} />}
        </div>
      </main>
    </div>
  );
}

export default App;
