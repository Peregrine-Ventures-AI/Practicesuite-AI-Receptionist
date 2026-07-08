import { useEffect, useRef, useState } from "react";
import { MagnifyingGlass, UploadSimple } from "@phosphor-icons/react";
import { toast } from "sonner";
import api, { formatApiError } from "../lib/api";
import {
  Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription, DialogFooter,
} from "./ui/dialog";
import {
  Select, SelectContent, SelectItem, SelectTrigger, SelectValue,
} from "./ui/select";
import { Checkbox } from "./ui/checkbox";
import { Chip } from "./CallBadges";

const inputCls =
  "h-9 w-full rounded-md border border-zinc-800 bg-zinc-900 px-3 text-sm text-zinc-200 focus:border-zinc-400 focus:outline-none disabled:opacity-50";
const labelCls = "mb-1 block text-xs font-medium uppercase tracking-[0.12em] text-zinc-500";
const selectCls = "h-9 w-full border-zinc-800 bg-zinc-900 text-sm text-zinc-200 focus:ring-0 focus:border-zinc-400 disabled:opacity-50";

export const CAMPAIGN_TYPES = [
  ["invoice_reminder", "Invoice reminder"], ["overdue_invoice", "Overdue invoice"],
  ["appointment_reminder", "Appointment reminder"], ["missing_documents", "Missing documents"],
  ["tax_return_info", "Tax return info"], ["bas_lodgement", "BAS lodgement"],
  ["engagement_letter", "Engagement letter"], ["onboarding", "Onboarding"],
  ["ato_payment_plan", "ATO payment plan"], ["general_checkin", "General check-in"],
];
export const CAMPAIGN_TYPE_LABELS = Object.fromEntries(CAMPAIGN_TYPES);

export const PROVIDER_LABELS = {
  simulated: "Simulated (LLM)",
  elevenlabs: "ElevenLabs — MOCKED / Not Connected",
  retell: "Retell — MOCKED / Not Connected",
};

const CAMPAIGN_STATUS_TONE = {
  draft: "zinc", scheduled: "amber", running: "emerald",
  completed: "emerald", paused: "amber", cancelled: "dim",
};
export const CampaignStatusChip = ({ value, testId }) => (
  <Chip tone={CAMPAIGN_STATUS_TONE[value] || "zinc"} testId={testId}>{(value || "").replace(/_/g, " ")}</Chip>
);

export const CampaignProgress = ({ campaign, big = false, testId }) => {
  const total = campaign.total_targets || 0;
  const pct = total ? Math.round((campaign.called / total) * 100) : 0;
  return (
    <div data-testid={testId}>
      <div className="flex items-end justify-between">
        <p className={`font-mono-data ${big ? "text-sm" : "text-[10px]"} text-zinc-400`}>
          {campaign.called}/{total} called
          {campaign.retry_pending > 0 && <span className="text-amber-400"> · {campaign.retry_pending} retry pending</span>}
        </p>
        <p className={`font-mono-data ${big ? "text-sm" : "text-[10px]"} text-zinc-500`}>{pct}%</p>
      </div>
      <div className={`mt-1.5 w-full overflow-hidden rounded-full bg-white/10 ${big ? "h-3" : "h-1.5"}`}>
        <div className="h-full rounded-full bg-emerald-400 transition-[width] duration-500" style={{ width: `${pct}%` }} />
      </div>
    </div>
  );
};

const contactName = (c) => `${c.first_name || ""} ${c.last_name || ""}`.trim() || c.business_name || "Unnamed";

const EMPTY = {
  name: "", campaign_type: "invoice_reminder", script_id: null, script_text: "",
  voice_provider: "simulated", schedule_at: "", max_attempts: 2,
  retry_interval_minutes: 60, fallback_channel: "none", follow_up_assignee: null,
};

export const CampaignFormDialog = ({ open, onOpenChange, campaign, onSaved }) => {
  const isEdit = Boolean(campaign?.id);
  const targetsLocked = isEdit && campaign.status !== "draft";
  const [form, setForm] = useState(EMPTY);
  const [scriptMode, setScriptMode] = useState("custom"); // script | custom
  const [scripts, setScripts] = useState([]);
  const [users, setUsers] = useState([]);
  const [contacts, setContacts] = useState([]);
  const [selected, setSelected] = useState(new Set());
  const [search, setSearch] = useState("");
  const [saving, setSaving] = useState(false);
  const [uploading, setUploading] = useState(false);
  const fileRef = useRef(null);

  const loadContacts = () =>
    api.get("/contacts", { params: { limit: 200 } }).then((r) => setContacts(r.data.items));

  useEffect(() => {
    if (!open) return;
    api.get("/scripts").then((r) => setScripts(r.data)).catch(() => {});
    api.get("/users").then((r) => setUsers(r.data.filter((u) => u.role !== "super_admin"))).catch(() => {});
    loadContacts();
    if (campaign) {
      setForm({
        ...EMPTY, ...Object.fromEntries(Object.entries(campaign).filter(([k]) => k in EMPTY)),
        script_text: campaign.script_text || "", schedule_at: campaign.schedule_at || "",
      });
      setScriptMode(campaign.script_id ? "script" : "custom");
      setSelected(new Set((campaign.targets || []).map((t) => t.contact_id)));
    } else {
      setForm(EMPTY);
      setScriptMode("custom");
      setSelected(new Set());
    }
    setSearch("");
  }, [open, campaign]);

  const set = (key) => (e) => setForm((f) => ({ ...f, [key]: e.target.value }));
  const setSel = (key) => (v) => setForm((f) => ({ ...f, [key]: v === "none" ? null : v }));

  const toggle = (id) => {
    if (targetsLocked) return;
    setSelected((s) => {
      const next = new Set(s);
      next.has(id) ? next.delete(id) : next.add(id);
      return next;
    });
  };

  const uploadCsv = async (e) => {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;
    setUploading(true);
    try {
      const fd = new FormData();
      fd.append("file", file);
      const { data } = await api.post("/campaigns/parse-csv", fd);
      const ids = [...data.matched, ...data.created].map((r) => r.id);
      setSelected((s) => new Set([...s, ...ids]));
      await loadContacts();
      toast.success(
        `CSV mapped: ${data.matched.length} matched to existing contacts, ${data.created.length} placeholder contact${data.created.length === 1 ? "" : "s"} created${data.skipped ? `, ${data.skipped} row(s) skipped` : ""}`
      );
    } catch (err) {
      toast.error(formatApiError(err.response?.data?.detail) || "CSV upload failed");
    } finally {
      setUploading(false);
    }
  };

  const submit = async (e) => {
    e.preventDefault();
    if (!targetsLocked && selected.size === 0) return toast.error("Pick at least one target contact");
    if (scriptMode === "script" && !form.script_id) return toast.error("Pick a script or switch to custom text");
    if (scriptMode === "custom" && !form.script_text.trim()) return toast.error("Write the call script text");
    setSaving(true);
    try {
      const payload = {
        ...form,
        script_id: scriptMode === "script" ? form.script_id : null,
        script_text: scriptMode === "custom" ? form.script_text.trim() : null,
        schedule_at: form.schedule_at || null,
        max_attempts: Number(form.max_attempts),
        retry_interval_minutes: Number(form.retry_interval_minutes),
      };
      if (!targetsLocked) payload.contact_ids = [...selected];
      const { data } = isEdit
        ? await api.put(`/campaigns/${campaign.id}`, payload)
        : await api.post("/campaigns", payload);
      toast.success(isEdit ? "Campaign updated" : "Campaign created");
      onOpenChange(false);
      onSaved?.(data);
    } catch (err) {
      toast.error(formatApiError(err.response?.data?.detail) || "Failed to save campaign");
    } finally {
      setSaving(false);
    }
  };

  const filtered = contacts.filter((c) => {
    if (!search.trim()) return true;
    const s = search.toLowerCase();
    return contactName(c).toLowerCase().includes(s) || (c.mobile || c.phone || "").includes(s);
  });

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-h-[92vh] max-w-2xl overflow-y-auto border-white/10 bg-[#141416] text-zinc-200">
        <DialogHeader>
          <DialogTitle className="font-heading text-lg font-medium tracking-tight">
            {isEdit ? "Edit campaign" : "New outbound campaign"}
          </DialogTitle>
          <DialogDescription className="text-xs text-zinc-500">
            The AI receptionist calls each target. Calls run on the <span className="text-amber-400">Simulated</span> provider — no real phone calls are made.
          </DialogDescription>
        </DialogHeader>
        <form onSubmit={submit} className="space-y-4" data-testid="campaign-form">
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className={labelCls}>Campaign name</label>
              <input data-testid="campaign-name-input" required className={inputCls} value={form.name} onChange={set("name")} placeholder="e.g. July invoice reminders" />
            </div>
            <div>
              <label className={labelCls}>Type</label>
              <Select value={form.campaign_type} onValueChange={setSel("campaign_type")}>
                <SelectTrigger data-testid="campaign-type-select" className={selectCls}><SelectValue /></SelectTrigger>
                <SelectContent className="max-h-60 border-white/10 bg-[#1C1C1F] text-zinc-200">
                  {CAMPAIGN_TYPES.map(([v, l]) => <SelectItem key={v} value={v}>{l}</SelectItem>)}
                </SelectContent>
              </Select>
            </div>
          </div>

          {/* Script */}
          <div>
            <div className="flex items-center justify-between">
              <label className={labelCls}>Call script</label>
              <div className="flex gap-1 rounded-md border border-white/10 p-0.5">
                {[["script", "From Scripts module"], ["custom", "Custom text"]].map(([m, l]) => (
                  <button key={m} type="button" data-testid={`campaign-script-mode-${m}`} onClick={() => setScriptMode(m)}
                    className={`h-6 rounded px-2 text-[10px] transition-colors duration-150 ${scriptMode === m ? "bg-white/10 text-white" : "text-zinc-500 hover:text-zinc-300"}`}>
                    {l}
                  </button>
                ))}
              </div>
            </div>
            {scriptMode === "script" ? (
              <Select value={form.script_id || "none"} onValueChange={setSel("script_id")}>
                <SelectTrigger data-testid="campaign-script-select" className={selectCls}><SelectValue placeholder="Pick a script" /></SelectTrigger>
                <SelectContent className="max-h-60 border-white/10 bg-[#1C1C1F] text-zinc-200">
                  <SelectItem value="none">Pick a script…</SelectItem>
                  {scripts.map((s) => <SelectItem key={s.id} value={s.id}>{s.name}</SelectItem>)}
                </SelectContent>
              </Select>
            ) : (
              <textarea data-testid="campaign-script-text-input" rows={3}
                className="w-full rounded-md border border-zinc-800 bg-zinc-900 px-3 py-2 text-sm text-zinc-200 focus:border-zinc-400 focus:outline-none"
                value={form.script_text} onChange={set("script_text")}
                placeholder="What should the AI say once the client answers?" />
            )}
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className={labelCls}>Voice provider</label>
              <Select value={form.voice_provider} onValueChange={setSel("voice_provider")}>
                <SelectTrigger data-testid="campaign-provider-select" className={selectCls}><SelectValue /></SelectTrigger>
                <SelectContent className="border-white/10 bg-[#1C1C1F] text-zinc-200">
                  {Object.entries(PROVIDER_LABELS).map(([v, l]) => <SelectItem key={v} value={v}>{l}</SelectItem>)}
                </SelectContent>
              </Select>
            </div>
            <div>
              <label className={labelCls}>Schedule (optional)</label>
              <input data-testid="campaign-schedule-input" type="datetime-local" className={inputCls}
                value={form.schedule_at} onChange={set("schedule_at")} />
              <p className="mt-1 text-[10px] text-zinc-600">Leave empty to run manually from the campaign page.</p>
            </div>
          </div>

          <div className="grid grid-cols-4 gap-3">
            <div>
              <label className={labelCls}>Max attempts</label>
              <input data-testid="campaign-max-attempts-input" type="number" min={1} max={5} className={inputCls}
                value={form.max_attempts} onChange={set("max_attempts")} />
            </div>
            <div>
              <label className={labelCls}>Retry after (min)</label>
              <input data-testid="campaign-retry-interval-input" type="number" min={5} className={inputCls}
                value={form.retry_interval_minutes} onChange={set("retry_interval_minutes")} />
            </div>
            <div>
              <label className={labelCls}>Fallback channel</label>
              <Select value={form.fallback_channel} onValueChange={setSel("fallback_channel")}>
                <SelectTrigger data-testid="campaign-fallback-select" className={selectCls}><SelectValue /></SelectTrigger>
                <SelectContent className="border-white/10 bg-[#1C1C1F] text-zinc-200">
                  {[["none", "None"], ["sms", "SMS (MOCKED)"], ["email", "Email (MOCKED)"], ["whatsapp", "WhatsApp (MOCKED)"]].map(([v, l]) => (
                    <SelectItem key={v} value={v}>{l}</SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <div>
              <label className={labelCls}>Follow-up assignee</label>
              <Select value={form.follow_up_assignee || "none"} onValueChange={setSel("follow_up_assignee")}>
                <SelectTrigger data-testid="campaign-assignee-select" className={selectCls}><SelectValue /></SelectTrigger>
                <SelectContent className="border-white/10 bg-[#1C1C1F] text-zinc-200">
                  <SelectItem value="none">Auto-route</SelectItem>
                  {users.map((u) => <SelectItem key={u.id} value={u.id}>{u.name}</SelectItem>)}
                </SelectContent>
              </Select>
            </div>
          </div>

          {/* Targets */}
          <div>
            <div className="flex items-center justify-between">
              <label className={labelCls}>
                Targets <span className="normal-case tracking-normal text-emerald-400">({selected.size} selected)</span>
              </label>
              {!targetsLocked && (
                <button type="button" data-testid="campaign-csv-upload-button" disabled={uploading}
                  onClick={() => fileRef.current?.click()}
                  className="flex h-7 items-center gap-1.5 rounded-md border border-white/10 px-2.5 text-[11px] text-zinc-300 transition-colors duration-150 hover:bg-white/5 disabled:opacity-50">
                  <UploadSimple size={12} /> {uploading ? "Mapping…" : "Upload CSV (phone, name)"}
                </button>
              )}
              <input ref={fileRef} type="file" accept=".csv,text/csv" className="hidden" onChange={uploadCsv} data-testid="campaign-csv-file-input" />
            </div>
            {targetsLocked ? (
              <p className="rounded-md border border-white/10 bg-[#101012] px-3 py-2 text-xs text-zinc-500">
                Targets are locked once a campaign leaves draft.
              </p>
            ) : (
              <div className="rounded-md border border-zinc-800 bg-zinc-900">
                <div className="relative border-b border-zinc-800">
                  <MagnifyingGlass size={13} className="absolute left-3 top-1/2 -translate-y-1/2 text-zinc-600" />
                  <input data-testid="campaign-target-search-input" className="h-8 w-full bg-transparent pl-8 pr-3 text-xs text-zinc-200 focus:outline-none"
                    placeholder="Search contacts…" value={search} onChange={(e) => setSearch(e.target.value)} />
                </div>
                <div className="max-h-44 overflow-y-auto" data-testid="campaign-target-list">
                  {filtered.filter((c) => c.mobile || c.phone).map((c) => (
                    <label key={c.id} data-testid={`campaign-target-row-${c.id}`}
                      className="flex cursor-pointer items-center gap-2.5 px-3 py-1.5 text-sm transition-colors duration-150 hover:bg-white/5">
                      <Checkbox checked={selected.has(c.id)} onCheckedChange={() => toggle(c.id)}
                        className="border-zinc-700 data-[state=checked]:bg-emerald-500 data-[state=checked]:border-emerald-500" />
                      <span className="text-zinc-200">{contactName(c)}</span>
                      <span className="ml-auto font-mono-data text-[10px] text-zinc-600">{c.mobile || c.phone}</span>
                    </label>
                  ))}
                  {filtered.length === 0 && (
                    <p className="px-3 py-4 text-center text-xs text-zinc-600">No contacts match.</p>
                  )}
                </div>
              </div>
            )}
          </div>

          <DialogFooter>
            <button type="button" onClick={() => onOpenChange(false)}
              className="h-9 rounded-md border border-white/10 px-4 text-sm text-zinc-300 transition-colors duration-150 hover:bg-white/5">
              Cancel
            </button>
            <button data-testid="campaign-form-submit-button" type="submit" disabled={saving}
              className="h-9 rounded-md bg-emerald-500 px-4 text-sm font-medium text-zinc-950 transition-colors duration-150 hover:bg-emerald-400 disabled:opacity-60">
              {saving ? "Saving…" : isEdit ? "Save changes" : "Create campaign"}
            </button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
};
