import "@/App.css";
import { BrowserRouter, Routes, Route } from "react-router-dom";

const Placeholder = () => (
  <div
    data-testid="phase0-placeholder"
    style={{
      minHeight: "100vh",
      display: "flex",
      flexDirection: "column",
      alignItems: "center",
      justifyContent: "center",
      background: "#0f172a",
      color: "#e2e8f0",
      fontFamily: "Georgia, serif",
      gap: "12px",
      textAlign: "center",
      padding: "24px",
    }}
  >
    <h1 style={{ fontSize: "2rem", margin: 0 }}>Practice Suite — AI Receptionist</h1>
    <p style={{ color: "#94a3b8", maxWidth: "480px" }}>
      Phase 0: LLM call simulation pipeline (backend only). The Simulate
      Incoming Call UI arrives in Phase 2.
    </p>
    <code style={{ background: "#1e293b", padding: "8px 16px", borderRadius: "6px", fontSize: "0.85rem" }}>
      POST /api/simulate/call
    </code>
  </div>
);

function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="*" element={<Placeholder />} />
      </Routes>
    </BrowserRouter>
  );
}

export default App;
