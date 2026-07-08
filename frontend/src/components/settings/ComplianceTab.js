import { useEffect, useState } from "react";
import { toast } from "sonner";
import api, { formatApiError } from "../../lib/api";
import { Switch } from "../ui/switch";
import { inputCls, labelCls, cardCls, saveBtnCls } from "./ProfileTab";

export const ComplianceTab = () => {
  const [form, setForm] = useState(null);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    api.get("/settings/compliance").then((r) => setForm(r.data)).catch(() => {});
  }, []);

  if (!form) return <p className="font-mono-data text-[10px] uppercase tracking-[0.15em] text-zinc-600">// loading</p>;

  const save = async () => {
    setSaving(true);
    try {
      const { data } = await api.put("/settings/compliance", form);
      setForm(data);
      toast.success("Compliance settings saved");
    } catch (err) {
      toast.error(formatApiError(err.response?.data?.detail) || "Save failed");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="space-y-5" data-testid="settings-compliance-tab">
      <div className={cardCls}>
        <div className="grid grid-cols-2 gap-6">
          <div>
            <label className={labelCls}>Data retention (days)</label>
            <input data-testid="compliance-retention-input" type="number" min={30} max={36500} className={inputCls}
              value={form.retention_days}
              onChange={(e) => setForm((f) => ({ ...f, retention_days: e.target.value }))} />
            <p className="mt-1.5 text-[11px] text-zinc-600">
              Stored and surfaced only — an automated deletion job is a future enhancement.
            </p>
          </div>
          <div className="flex items-start justify-between rounded-md border border-white/10 bg-[#101012] px-4 py-3">
            <div>
              <p className="text-sm text-zinc-200">Call recording consent message</p>
              <p className="mt-0.5 text-[11px] text-zinc-600">Played/stated at the start of recorded calls.</p>
            </div>
            <Switch data-testid="compliance-consent-toggle" checked={form.recording_consent_enabled}
              onCheckedChange={(c) => setForm((f) => ({ ...f, recording_consent_enabled: c }))}
              className="data-[state=checked]:bg-emerald-500" />
          </div>
        </div>
        <div className="mt-4">
          <label className={labelCls}>Consent message</label>
          <input data-testid="compliance-consent-input" className={inputCls} value={form.consent_message}
            onChange={(e) => setForm((f) => ({ ...f, consent_message: e.target.value }))} />
        </div>
        <div className="mt-4">
          <label className={labelCls}>Privacy notice</label>
          <textarea data-testid="compliance-privacy-input" rows={4}
            className="w-full rounded-md border border-zinc-800 bg-zinc-900 px-3 py-2 text-sm text-zinc-200 focus:border-zinc-400 focus:outline-none"
            value={form.privacy_notice}
            onChange={(e) => setForm((f) => ({ ...f, privacy_notice: e.target.value }))} />
        </div>
      </div>
      <button data-testid="compliance-save-button" onClick={save} disabled={saving} className={saveBtnCls}>
        {saving ? "Saving…" : "Save compliance settings"}
      </button>
    </div>
  );
};
