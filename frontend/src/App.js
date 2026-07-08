import "@/App.css";
import { BrowserRouter, Routes, Route, Navigate } from "react-router-dom";
import { Toaster } from "sonner";
import { AuthProvider, useAuth } from "@/context/AuthContext";
import { AppShell } from "@/components/AppShell";
import LoginPage from "@/pages/LoginPage";
import ContactsPage from "@/pages/ContactsPage";
import ContactDetailPage from "@/pages/ContactDetailPage";
import DashboardPage from "@/pages/DashboardPage";
import CallsPage from "@/pages/CallsPage";
import CallDetailPage from "@/pages/CallDetailPage";
import TasksPage from "@/pages/TasksPage";
import AppointmentsPage from "@/pages/AppointmentsPage";
import AppointmentSettingsPage from "@/pages/AppointmentSettingsPage";
import KnowledgeBasePage from "@/pages/KnowledgeBasePage";
import ArticleEditorPage from "@/pages/ArticleEditorPage";
import ScriptsRulesPage from "@/pages/ScriptsRulesPage";
import OutboundPage from "@/pages/OutboundPage";
import CampaignDetailPage from "@/pages/CampaignDetailPage";
import WhatsAppPage from "@/pages/WhatsAppPage";
import ReportsPage from "@/pages/ReportsPage";
import IntegrationsPage from "@/pages/IntegrationsPage";
import SettingsPage from "@/pages/SettingsPage";
import AuditLogsPage from "@/pages/AuditLogsPage";

const Protected = () => {
  const { user } = useAuth();
  if (user === undefined) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-[#0A0A0B]">
        <p className="font-mono-data text-xs uppercase tracking-[0.2em] text-zinc-600">// loading</p>
      </div>
    );
  }
  if (!user) return <Navigate to="/login" replace />;
  return <AppShell />;
};

function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route element={<Protected />}>
            <Route path="/" element={<DashboardPage />} />
            <Route path="/calls" element={<CallsPage />} />
            <Route path="/calls/:id" element={<CallDetailPage />} />
            <Route path="/tasks" element={<TasksPage />} />
            <Route path="/appointments" element={<AppointmentsPage />} />
            <Route path="/appointments/settings" element={<AppointmentSettingsPage />} />
            <Route path="/calendar" element={<AppointmentsPage />} />
            <Route path="/contacts" element={<ContactsPage />} />
            <Route path="/contacts/:id" element={<ContactDetailPage />} />
            <Route path="/knowledge-base" element={<KnowledgeBasePage />} />
            <Route path="/knowledge-base/new" element={<ArticleEditorPage />} />
            <Route path="/knowledge-base/:id" element={<ArticleEditorPage />} />
            <Route path="/scripts" element={<ScriptsRulesPage />} />
            <Route path="/outbound" element={<OutboundPage />} />
            <Route path="/outbound/:id" element={<CampaignDetailPage />} />
            <Route path="/whatsapp" element={<WhatsAppPage />} />
            <Route path="/reports" element={<ReportsPage />} />
            <Route path="/integrations" element={<IntegrationsPage />} />
            <Route path="/settings" element={<SettingsPage />} />
            <Route path="/audit-logs" element={<AuditLogsPage />} />
          </Route>
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
        <Toaster position="bottom-right" theme="dark" richColors />
      </AuthProvider>
    </BrowserRouter>
  );
}

export default App;
