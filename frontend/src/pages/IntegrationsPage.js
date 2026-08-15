import { useCallback, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  Waveform, CalendarBlank, Briefcase, ChatsCircle, Receipt, Copy, PlugsConnected, Brain,
} from "@phosphor-icons/react";
import { toast } from "sonner";
import api, { formatApiError } from "../lib/api";
import { Chip } from "../components/CallBadges";
import {
  Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription, DialogFooter,
} from "../components/ui/dialog";

const CATEGORY_ORDER = ["ai_models", "voice_ai", "calendar", "practice_management", "communication", "accounting"];
const CATEGORY_ICONS = { ai_models: Brain, voice_ai: Waveform, calendar: CalendarBlank, practice_management: Briefcase, communication: ChatsCircle, accounting: Receipt };

const STATUS_CHIP = {
  active: ["emerald", "active"],
  connected: ["emerald", "connected via Emergent LLM key"],
  configured_unverified: ["amber", "configured (unverified)"],
  not_connected: ["zinc", "not connected"],
  coming_soon: ["dim", "coming soon"],
};
const StatusChip = ({ status, testId }) => {
  const [tone, label] = STATUS_CHIP[status] || ["zinc", status];
  return <Chip tone={tone} testId={testId}>{label}</Chip>;
};

const inputCls =
  "h-9 w-full rounded-md border border-zinc-800 bg-zinc-900 px-3 text-sm text-zinc-200 focus:border-zinc-400 focus:outline-none";
const labelCls = "mb-1 block text-xs font-medium uppercase tracking-[0.12em] text-zinc-500";

const ConfigDialog = ({ integration, onOpenChange, onSaved }) => {
  const [form, setForm] = useState({});
  const [saving, setSaving] = useState(false);
  const backendUrl = process.env.REACT_APP_BACKEND_URL;

  useEffect(() => {
    if (integration) setForm({ ...integration.config });
  }, [integration]);

  if (!integration) return null;

  const save = async () => {
    setSaving(true);
    try {
      const { data } = await api.put(`/integrations/${integration.provider}`, { config: form });
      toast.success(`${integration.name} saved — status: configured (unverified). Credentials are stored encrypted.`);
      onOpenChange(false);
      onSaved(data);
    } catch (err) {
      toast.error(formatApiError(err.response?.data?.detail) || "Save failed");
    } finally {
      setSaving(false);
    }
  };

  const disconnect = async () => {
    try {
      const { data } = await api.delete(`/integrations/${integration.provider}`);
      toast.success(`${integration.name} disconnected — credentials removed`);
      onOpenChange(false);
      onSaved(data);
    } catch (err) {
      toast.error(formatApiError(err.response?.data?.detail) || "Disconnect failed");
    }
  };

  const copy = (text) => {
    navigator.clipboard?.writeText(text);
    toast.success("Copied to clipboard");
  };

  return (
    <Dialog open onOpenChange={onOpenChange}>
      <DialogContent className="max-h-[90vh] max-w-lg overflow-y-auto border-white/10 bg-[#141416] text-zinc-200">
        <DialogHeader>
          <DialogTitle className="font-heading text-lg font-medium tracking-tight">Configure {integration.name}</DialogTitle>
          <DialogDescription className="text-xs text-zinc-500">
            Credentials are encrypted at rest and shown masked. Saving keeps the status{" "}
            <span className="text-amber-400">configured (unverified)</span> — nothing is claimed connected until verified live.
          </DialogDescription>
        </DialogHeader>

        <div className="space-y-3" data-testid="integration-config-form">
          {integration.fields.map((f) => (
            <div key={f.key}>
              <label className={labelCls}>{f.label}{f.secret && <span className="ml-1 text-zinc-700">(secret)</span>}</label>
              <input data-testid={`integration-field-${f.key}`} className={inputCls}
                placeholder={f.placeholder || (f.secret ? "••••••••" : "")}
                value={form[f.key] || ""}
                onChange={(e) => setForm((x) => ({ ...x, [f.key]: e.target.value }))} />
            </div>
          ))}
        </div>

        {integration.webhook_endpoints && (
          <div className="rounded-md border border-white/10 bg-[#101012] p-4" data-testid="integration-webhooks-block">
            <p className={labelCls}>Webhook endpoints (paste into your {integration.name} agent)</p>
            <div className="space-y-1.5">
              {integration.webhook_endpoints.map((ep) => (
                <div key={ep} className="flex items-center gap-2">
                  <code className="min-w-0 flex-1 truncate rounded bg-black/40 px-2 py-1 font-mono-data text-[10px] text-emerald-400">
                    {backendUrl}{ep}
                  </code>
                  <button data-testid={`copy-webhook-${ep.split("/").pop()}`} onClick={() => copy(`${backendUrl}${ep}`)}
                    className="text-zinc-500 transition-colors duration-150 hover:text-zinc-200"><Copy size={13} /></button>
                </div>
              ))}
            </div>
            <p className="mt-3 text-[11px] leading-relaxed text-zinc-500">
              {integration.webhook_payload_doc?.signature}
            </p>
            <details className="mt-2">
              <summary className="cursor-pointer font-mono-data text-[10px] uppercase tracking-[0.12em] text-zinc-500 hover:text-zinc-300">
                expected payload shapes
              </summary>
              <pre className="mt-2 overflow-x-auto rounded bg-black/40 p-2 font-mono-data text-[10px] leading-relaxed text-zinc-400">
{JSON.stringify(Object.fromEntries(Object.entries(integration.webhook_payload_doc || {}).filter(([k]) => k !== "signature")), null, 2)}
              </pre>
            </details>
          </div>
        )}

        <DialogFooter className="gap-2">
          {integration.status === "configured_unverified" && (
            <button data-testid="integration-disconnect-button" onClick={disconnect}
              className="h-9 rounded-md border border-red-400/30 px-3 text-sm text-red-400 transition-colors duration-150 hover:bg-red-400/10">
              Disconnect
            </button>
          )}
          <button onClick={() => onOpenChange(false)}
            className="h-9 rounded-md border border-white/10 px-4 text-sm text-zinc-300 transition-colors duration-150 hover:bg-white/5">
            Cancel
          </button>
          <button data-testid="integration-save-button" onClick={save} disabled={saving}
            className="h-9 rounded-md bg-emerald-500 px-4 text-sm font-medium text-zinc-950 transition-colors duration-150 hover:bg-emerald-400 disabled:opacity-60">
            {saving ? "Saving…" : "Save configuration"}
          </button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
};

export default function IntegrationsPage() {
  const navigate = useNavigate();
  const [items, setItems] = useState(null);
  const [configuring, setConfiguring] = useState(null);

  const load = useCallback(() => {
    api.get("/integrations").then((r) => setItems(r.data)).catch(() => setItems([]));
  }, []);
  useEffect(() => { load(); }, [load]);

  const act = async (provider, action, name) => {
    try {
      const { data } = await api.post(`/integrations/${provider}/${action}`);
      toast.warning(data.message, { duration: 6000 });
      if (action === "sync") load();
    } catch (err) {
      toast.error(formatApiError(err.response?.data?.detail) || "Action failed");
    }
  };

  if (!items) {
    return <p className="px-8 py-16 text-center font-mono-data text-[10px] uppercase tracking-[0.2em] text-zinc-600">// loading</p>;
  }

  return (
    <div className="px-8 py-8" data-testid="integrations-page">
      <h1 className="font-heading text-3xl font-medium tracking-tight">Integrations</h1>
      <p className="mt-1 text-sm text-zinc-500">
        All third-party connections are <span className="text-amber-400">MOCKED but API-ready</span> — webhook endpoints are live,
        credentials are stored encrypted, nothing is claimed connected until verified against a live provider.
      </p>

      {CATEGORY_ORDER.map((cat) => {
        const group = items.filter((i) => i.category === cat);
        if (!group.length) return null;
        const Icon = CATEGORY_ICONS[cat] || PlugsConnected;
        return (
          <div key={cat} className="mt-8">
            <p className="flex items-center gap-2 font-mono-data text-[10px] uppercase tracking-[0.18em] text-zinc-500">
              <Icon size={13} /> {group[0].category_label}
            </p>
            <div className="mt-3 grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-3" data-testid={`integrations-group-${cat}`}>
              {group.map((i) => (
                <div key={i.provider} data-testid={`integration-card-${i.provider}`}
                  className={`rounded-md border border-white/10 bg-[#141416] p-4 ${i.kind === "coming_soon" ? "opacity-50" : ""}`}>
                  <div className="flex items-center gap-2">
                    <p className="font-heading text-sm font-medium tracking-tight text-zinc-100">{i.name}</p>
                    <span className="ml-auto"><StatusChip status={i.status} testId={`integration-status-${i.provider}`} /></span>
                  </div>
                  <p className="mt-1.5 min-h-[32px] text-[11px] leading-relaxed text-zinc-500">{i.description}</p>
                  {i.last_sync_requested_at && (
                    <p className="mt-1 font-mono-data text-[9px] text-zinc-600">
                      last sync: never (mocked) · requested {new Date(i.last_sync_requested_at).toLocaleString("en-AU", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" })}
                    </p>
                  )}
                  {i.kind === "configurable" && (
                    <div className="mt-3 flex flex-wrap gap-2">
                      <button data-testid={`integration-configure-${i.provider}`} onClick={() => setConfiguring(i)}
                        className="h-7 rounded-md border border-white/10 px-2.5 text-[11px] text-zinc-300 transition-colors duration-150 hover:bg-white/5">
                        Configure
                      </button>
                      {i.actions.includes("test_call") && (
                        <button data-testid={`integration-test-${i.provider}`} onClick={() => act(i.provider, "test", i.name)}
                          className="h-7 rounded-md border border-amber-400/30 px-2.5 text-[11px] text-amber-400 transition-colors duration-150 hover:bg-amber-400/10">
                          Test call
                        </button>
                      )}
                      {i.actions.includes("sync_contacts") && (
                        <button data-testid={`integration-sync-${i.provider}`} onClick={() => act(i.provider, "sync", i.name)}
                          className="h-7 rounded-md border border-amber-400/30 px-2.5 text-[11px] text-amber-400 transition-colors duration-150 hover:bg-amber-400/10">
                          Sync contacts
                        </button>
                      )}
                    </div>
                  )}
                  {i.kind === "internal" && <p className="mt-3 font-mono-data text-[10px] uppercase tracking-[0.12em] text-emerald-400">always active</p>}
                  {i.kind === "live" && (
                    <div className="mt-3 flex items-center gap-3">
                      <p className="font-mono-data text-[10px] uppercase tracking-[0.12em] text-emerald-400">live — not mocked</p>
                      <button data-testid={`integration-settings-link-${i.provider}`} onClick={() => navigate("/settings")}
                        className="h-7 rounded-md border border-white/10 px-2.5 text-[11px] text-zinc-300 transition-colors duration-150 hover:bg-white/5">
                        Choose model in Settings
                      </button>
                    </div>
                  )}
                </div>
              ))}
            </div>
          </div>
        );
      })}

      <ConfigDialog integration={configuring} onOpenChange={(v) => !v && setConfiguring(null)}
        onSaved={() => load()} />
    </div>
  );
}
