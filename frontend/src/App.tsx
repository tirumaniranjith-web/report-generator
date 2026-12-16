import React, { useEffect, useState } from "react";
import { getSavedSession, saveSession } from "./api/client";
import { UserSession } from "./types";
import { LoginScreen } from "./components/LoginScreen";
import { NavPage, Sidebar } from "./components/Sidebar";
import { DashboardPage } from "./pages/DashboardPage";
import { CreateReportWizardPage } from "./pages/CreateReportWizardPage";
import { GeneratedReportsPage } from "./pages/GeneratedReportsPage";
import { VulnerabilityLibraryPage } from "./pages/VulnerabilityLibraryPage";
import { OwaspAssessmentPage } from "./pages/OwaspAssessmentPage";
import { TemplateManagementPage } from "./pages/TemplateManagementPage";
import { ReportComparisonPage } from "./pages/ReportComparisonPage";
import { SettingsPage } from "./pages/SettingsPage";

export function App() {
  const [session, setSession] = useState<UserSession | null>(() => getSavedSession());
  const [page, setPage] = useState<NavPage>("dashboard");

  useEffect(() => {
    const onUnauth = () => setSession(null);
    window.addEventListener("vapt-unauthorized", onUnauth);
    return () => window.removeEventListener("vapt-unauthorized", onUnauth);
  }, []);

  if (!session) {
    return (
      <LoginScreen
        onSuccess={(s) => {
          saveSession(s);
          setSession(s);
        }}
      />
    );
  }

  const handleLogout = () => {
    saveSession(null);
    setSession(null);
  };

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 flex">
      <Sidebar active={page} onSelect={setPage} session={session} onLogout={handleLogout} />
      <main className="flex-1 min-w-0 p-6 lg:p-8 overflow-y-auto">
        <div className="max-w-7xl mx-auto">
          {page === "dashboard" && <DashboardPage onNavigate={setPage} />}
          {page === "create" && <CreateReportWizardPage />}
          {page === "reports" && <GeneratedReportsPage />}
          {page === "library" && <VulnerabilityLibraryPage />}
          {page === "owasp" && <OwaspAssessmentPage />}
          {page === "templates" && <TemplateManagementPage session={session} />}
          {page === "comparison" && <ReportComparisonPage />}
          {page === "settings" && <SettingsPage session={session} />}
        </div>
      </main>
    </div>
  );
}

export default App;
