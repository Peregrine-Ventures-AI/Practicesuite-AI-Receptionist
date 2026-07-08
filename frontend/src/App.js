import "@/App.css";
import { BrowserRouter, Routes, Route, Navigate } from "react-router-dom";
import { Toaster } from "sonner";
import { AuthProvider, useAuth } from "@/context/AuthContext";
import { AppShell } from "@/components/AppShell";
import LoginPage from "@/pages/LoginPage";
import ContactsPage from "@/pages/ContactsPage";
import ContactDetailPage from "@/pages/ContactDetailPage";
import ComingSoon from "@/pages/ComingSoon";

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
            <Route path="/" element={<ComingSoon title="Dashboard" note="Live call metrics and practice insights arrive in a later phase." />} />
            <Route path="/calls" element={<ComingSoon title="Calls" note="The call log and Simulate Incoming Call arrive in Phase 2." />} />
            <Route path="/tasks" element={<ComingSoon title="Tasks" />} />
            <Route path="/appointments" element={<ComingSoon title="Appointments" />} />
            <Route path="/calendar" element={<ComingSoon title="Calendar" />} />
            <Route path="/contacts" element={<ContactsPage />} />
            <Route path="/contacts/:id" element={<ContactDetailPage />} />
            <Route path="/knowledge-base" element={<ComingSoon title="Knowledge Base" />} />
            <Route path="/scripts" element={<ComingSoon title="Scripts & Rules" />} />
            <Route path="/outbound" element={<ComingSoon title="Outbound" />} />
            <Route path="/whatsapp" element={<ComingSoon title="WhatsApp" />} />
            <Route path="/reports" element={<ComingSoon title="Reports" />} />
            <Route path="/integrations" element={<ComingSoon title="Integrations" />} />
            <Route path="/settings" element={<ComingSoon title="Settings" />} />
            <Route path="/audit-logs" element={<ComingSoon title="Audit Logs" note="Events are already being recorded. The viewer arrives in a later phase." />} />
          </Route>
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
        <Toaster position="bottom-right" theme="dark" richColors />
      </AuthProvider>
    </BrowserRouter>
  );
}

export default App;
