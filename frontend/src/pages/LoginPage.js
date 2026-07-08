import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { Waveform } from "@phosphor-icons/react";
import { useAuth, ROLE_LABELS } from "../context/AuthContext";
import { formatApiError } from "../lib/api";

const DEMO_ACCOUNTS = [
  { email: "superadmin@practicesuite.com", role: "super_admin" },
  { email: "admin@kvtax.com.au", role: "practice_admin" },
  { email: "manager@kvtax.com.au", role: "reception_manager" },
  { email: "karthik@kvtax.com.au", role: "accountant" },
  { email: "priya@kvtax.com.au", role: "staff" },
];
const DEMO_PASSWORD = "Demo1234!";

export default function LoginPage() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  const submit = async (e) => {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
      await login(email, password);
      navigate("/");
    } catch (err) {
      setError(formatApiError(err.response?.data?.detail) || err.message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="grid min-h-screen bg-[#0A0A0B] text-zinc-50 lg:grid-cols-2">
      {/* Left: branding */}
      <div className="relative hidden overflow-hidden border-r border-white/10 lg:block">
        <img
          src="https://images.pexels.com/photos/9701960/pexels-photo-9701960.jpeg"
          alt=""
          className="absolute inset-0 h-full w-full object-cover opacity-20"
        />
        <div className="relative z-10 flex h-full flex-col justify-between p-12">
          <div className="flex items-center gap-3">
            <Waveform size={28} weight="bold" className="text-emerald-400" />
            <span className="font-heading text-lg font-medium tracking-tight">Practice Suite</span>
          </div>
          <div>
            <h1 className="font-heading text-4xl font-medium leading-tight tracking-tight sm:text-5xl">
              The AI receptionist
              <br />
              for accounting practices.
            </h1>
            <p className="mt-5 max-w-md text-sm leading-relaxed text-zinc-400">
              Every call answered, triaged and actioned — bookings, BAS queries,
              ATO matters and escalations, handled around the clock.
            </p>
            <p className="mt-8 font-mono-data text-[11px] uppercase tracking-[0.15em] text-zinc-500">
              KV Tax & Accounting — Sydney NSW
            </p>
          </div>
        </div>
      </div>

      {/* Right: form */}
      <div className="flex items-center justify-center px-6 py-12">
        <div className="w-full max-w-sm">
          <h2 className="font-heading text-2xl font-medium tracking-tight">Sign in</h2>
          <p className="mt-1 text-sm text-zinc-500">Use your practice account to continue.</p>

          <form onSubmit={submit} className="mt-8 space-y-4">
            <div>
              <label className="mb-1.5 block text-xs font-medium uppercase tracking-[0.15em] text-zinc-500">Email</label>
              <input
                data-testid="login-email-input"
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className="h-10 w-full rounded-md border border-zinc-800 bg-zinc-900 px-3 text-sm focus:border-zinc-400 focus:outline-none"
                placeholder="you@kvtax.com.au"
              />
            </div>
            <div>
              <label className="mb-1.5 block text-xs font-medium uppercase tracking-[0.15em] text-zinc-500">Password</label>
              <input
                data-testid="login-password-input"
                type="password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="h-10 w-full rounded-md border border-zinc-800 bg-zinc-900 px-3 text-sm focus:border-zinc-400 focus:outline-none"
                placeholder="••••••••"
              />
            </div>
            {error && (
              <p data-testid="login-error-message" className="rounded-md border border-red-500/30 bg-red-500/10 px-3 py-2 text-sm text-red-400">
                {error}
              </p>
            )}
            <button
              data-testid="login-submit-button"
              type="submit"
              disabled={loading}
              className="h-10 w-full rounded-md bg-zinc-50 text-sm font-medium text-zinc-950 transition-colors duration-150 hover:bg-white disabled:opacity-60"
            >
              {loading ? "Signing in…" : "Sign in"}
            </button>
          </form>

          <div className="mt-10">
            <p className="font-mono-data text-[11px] uppercase tracking-[0.15em] text-zinc-500">Demo accounts — password: {DEMO_PASSWORD}</p>
            <div className="mt-3 divide-y divide-white/5 rounded-md border border-white/10">
              {DEMO_ACCOUNTS.map((acc) => (
                <button
                  key={acc.email}
                  type="button"
                  data-testid={`login-demo-${acc.role}`}
                  onClick={() => {
                    setEmail(acc.email);
                    setPassword(DEMO_PASSWORD);
                  }}
                  className="flex w-full items-center justify-between px-3 py-2 text-left transition-colors duration-150 hover:bg-white/5"
                >
                  <span className="text-xs text-zinc-300">{acc.email}</span>
                  <span className="font-mono-data text-[10px] uppercase tracking-[0.1em] text-zinc-500">{ROLE_LABELS[acc.role]}</span>
                </button>
              ))}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
