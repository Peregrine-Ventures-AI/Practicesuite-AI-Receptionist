import { useEffect, useState } from "react";
import { PencilSimple, Trash, Plus } from "@phosphor-icons/react";
import { toast } from "sonner";
import api, { formatApiError } from "../lib/api";
import {
  Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription,
} from "./ui/dialog";
import {
  Select, SelectContent, SelectItem, SelectTrigger, SelectValue,
} from "./ui/select";
import { Switch } from "./ui/switch";
import { Chip } from "./CallBadges";

const inputCls =
  "h-9 w-full rounded-md border border-zinc-800 bg-zinc-900 px-3 text-sm text-zinc-200 focus:border-zinc-400 focus:outline-none";
const labelCls = "mb-1 block text-xs font-medium uppercase tracking-[0.12em] text-zinc-500";

export const TemplatesDialog = ({ open, onOpenChange, isAdmin, onChanged }) => {
  const [templates, setTemplates] = useState([]);
  const [settings, setSettings] = useState(null);
  const [editing, setEditing] = useState(null); // null | {} | template
  const [form, setForm] = useState({ name: "", body: "", approval_status: "draft" });
  const [saving, setSaving] = useState(false);

  const load = () => {
    api.get("/whatsapp/templates").then((r) => setTemplates(r.data)).catch(() => {});
    api.get("/whatsapp/settings").then((r) => setSettings(r.data)).catch(() => {});
  };
  useEffect(() => { if (open) { load(); setEditing(null); } }, [open]);

  const startEdit = (t) => {
    setEditing(t || {});
    setForm(t ? { name: t.name, body: t.body, approval_status: t.approval_status } : { name: "", body: "", approval_status: "draft" });
  };

  const save = async () => {
    if (!form.name.trim() || !form.body.trim()) return toast.error("Name and body are required");
    setSaving(true);
    try {
      const payload = { name: form.name, body: form.body, ...(isAdmin ? { approval_status: form.approval_status } : {}) };
      if (editing?.id) await api.put(`/whatsapp/templates/${editing.id}`, payload);
      else await api.post("/whatsapp/templates", payload);
      toast.success(editing?.id ? "Template updated" : "Template created");
      setEditing(null);
      load();
      onChanged?.();
    } catch (err) {
      toast.error(formatApiError(err.response?.data?.detail) || "Failed to save template");
    } finally {
      setSaving(false);
    }
  };

  const remove = async (t) => {
    try {
      await api.delete(`/whatsapp/templates/${t.id}`);
      toast.success("Template deleted");
      load();
      onChanged?.();
    } catch (err) {
      toast.error(formatApiError(err.response?.data?.detail) || "Delete failed");
    }
  };

  const toggleApproval = async (checked) => {
    try {
      const { data } = await api.put("/whatsapp/settings", { ...settings, require_template_approval: checked });
      setSettings(data);
      toast.success(checked ? "Template approval is now required" : "Template approval enforcement disabled");
    } catch (err) {
      toast.error(formatApiError(err.response?.data?.detail) || "Failed to update settings");
    }
  };

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-h-[90vh] max-w-xl overflow-y-auto border-white/10 bg-[#141416] text-zinc-200">
        <DialogHeader>
          <DialogTitle className="font-heading text-lg font-medium tracking-tight">WhatsApp templates</DialogTitle>
          <DialogDescription className="text-xs text-zinc-500">
            Placeholders like {"{name}"} are filled when inserted. All messaging is <span className="text-amber-400">SIMULATED</span>.
          </DialogDescription>
        </DialogHeader>

        {isAdmin && settings && (
          <div className="flex items-center justify-between rounded-md border border-white/10 bg-[#101012] px-4 py-3" data-testid="wa-settings-block">
            <div>
              <p className="text-sm text-zinc-200">Require template approval</p>
              <p className="text-[11px] text-zinc-500">When on, only approved templates can be sent in conversations.</p>
            </div>
            <Switch data-testid="wa-approval-toggle" checked={settings.require_template_approval}
              onCheckedChange={toggleApproval} className="data-[state=checked]:bg-emerald-500" />
          </div>
        )}

        {editing !== null ? (
          <div className="space-y-3" data-testid="wa-template-form">
            <div>
              <label className={labelCls}>Name</label>
              <input data-testid="wa-template-name-input" className={inputCls} value={form.name}
                onChange={(e) => setForm((f) => ({ ...f, name: e.target.value }))} />
            </div>
            <div>
              <label className={labelCls}>Body</label>
              <textarea data-testid="wa-template-body-input" rows={3}
                className="w-full rounded-md border border-zinc-800 bg-zinc-900 px-3 py-2 text-sm text-zinc-200 focus:border-zinc-400 focus:outline-none"
                value={form.body} onChange={(e) => setForm((f) => ({ ...f, body: e.target.value }))} />
            </div>
            {isAdmin && (
              <div className="w-40">
                <label className={labelCls}>Approval</label>
                <Select value={form.approval_status} onValueChange={(v) => setForm((f) => ({ ...f, approval_status: v }))}>
                  <SelectTrigger data-testid="wa-template-approval-select" className="h-9 w-full border-zinc-800 bg-zinc-900 text-sm text-zinc-200 focus:ring-0"><SelectValue /></SelectTrigger>
                  <SelectContent className="border-white/10 bg-[#1C1C1F] text-zinc-200">
                    <SelectItem value="draft">draft</SelectItem>
                    <SelectItem value="approved">approved</SelectItem>
                  </SelectContent>
                </Select>
              </div>
            )}
            <div className="flex justify-end gap-2">
              <button onClick={() => setEditing(null)}
                className="h-8 rounded-md border border-white/10 px-3 text-xs text-zinc-300 transition-colors duration-150 hover:bg-white/5">
                Back
              </button>
              <button data-testid="wa-template-save-button" onClick={save} disabled={saving}
                className="h-8 rounded-md bg-emerald-500 px-3 text-xs font-medium text-zinc-950 transition-colors duration-150 hover:bg-emerald-400 disabled:opacity-60">
                {saving ? "Saving…" : "Save template"}
              </button>
            </div>
          </div>
        ) : (
          <>
            <div className="space-y-2" data-testid="wa-template-list">
              {templates.map((t) => (
                <div key={t.id} className="rounded-md border border-white/10 bg-[#101012] px-3.5 py-2.5" data-testid={`wa-template-${t.id}`}>
                  <div className="flex items-center gap-2">
                    <p className="text-sm text-zinc-200">{t.name}</p>
                    <Chip tone={t.approval_status === "approved" ? "emerald" : "zinc"}>{t.approval_status}</Chip>
                    <div className="ml-auto flex gap-1.5">
                      <button data-testid={`wa-template-edit-${t.id}`} onClick={() => startEdit(t)}
                        className="text-zinc-500 transition-colors duration-150 hover:text-zinc-200"><PencilSimple size={14} /></button>
                      <button data-testid={`wa-template-delete-${t.id}`} onClick={() => remove(t)}
                        className="text-zinc-600 transition-colors duration-150 hover:text-red-400"><Trash size={14} /></button>
                    </div>
                  </div>
                  <p className="mt-1 line-clamp-2 text-xs leading-relaxed text-zinc-500">{t.body}</p>
                </div>
              ))}
              {templates.length === 0 && <p className="py-6 text-center text-xs text-zinc-600">No templates yet.</p>}
            </div>
            <button data-testid="wa-template-new-button" onClick={() => startEdit(null)}
              className="flex h-9 w-full items-center justify-center gap-2 rounded-md border border-dashed border-white/15 text-sm text-zinc-400 transition-colors duration-150 hover:bg-white/5 hover:text-zinc-200">
              <Plus size={14} /> New template
            </button>
          </>
        )}
      </DialogContent>
    </Dialog>
  );
};

export const SimulateInboundDialog = ({ open, onOpenChange, onDone }) => {
  const [contacts, setContacts] = useState([]);
  const [mode, setMode] = useState("contact"); // contact | phone
  const [contactId, setContactId] = useState("none");
  const [phone, setPhone] = useState("");
  const [topic, setTopic] = useState("");
  const [sending, setSending] = useState(false);

  useEffect(() => {
    if (open) {
      api.get("/contacts", { params: { limit: 200 } }).then((r) => setContacts(r.data.items)).catch(() => {});
      setTopic("");
    }
  }, [open]);

  const submit = async () => {
    if (!topic.trim()) return toast.error("Describe what the client messages about");
    const payload = { topic: topic.trim() };
    if (mode === "contact") {
      if (contactId === "none") return toast.error("Pick a contact");
      payload.contact_id = contactId;
    } else {
      if (!phone.trim()) return toast.error("Enter a phone number");
      payload.phone = phone.trim();
    }
    setSending(true);
    try {
      const { data } = await api.post("/whatsapp/simulate", payload);
      toast.success("Inbound message simulated");
      onOpenChange(false);
      onDone?.(data);
    } catch (err) {
      toast.error(formatApiError(err.response?.data?.detail) || "Simulation failed");
    } finally {
      setSending(false);
    }
  };

  return (
    <Dialog open={open} onOpenChange={(v) => !sending && onOpenChange(v)}>
      <DialogContent className="max-w-md border-white/10 bg-[#141416] text-zinc-200">
        <DialogHeader>
          <DialogTitle className="font-heading text-lg font-medium tracking-tight">Simulate inbound message</DialogTitle>
          <DialogDescription className="text-xs text-zinc-500">
            Generates a realistic client WhatsApp message (MOCKED — no real WhatsApp involved).
          </DialogDescription>
        </DialogHeader>
        <div className="space-y-4">
          <div className="flex gap-2">
            {[["contact", "Known contact"], ["phone", "Unknown number"]].map(([m, l]) => (
              <button key={m} data-testid={`wa-simulate-mode-${m}`} onClick={() => setMode(m)}
                className={`h-8 rounded-md border px-3 text-xs transition-colors duration-150 ${mode === m ? "border-white bg-white/10 text-white" : "border-white/10 text-zinc-400 hover:bg-white/5"}`}>
                {l}
              </button>
            ))}
          </div>
          {mode === "contact" ? (
            <Select value={contactId} onValueChange={setContactId}>
              <SelectTrigger data-testid="wa-simulate-contact-select" className="h-9 w-full border-zinc-800 bg-zinc-900 text-sm text-zinc-200 focus:ring-0">
                <SelectValue placeholder="Pick a contact" />
              </SelectTrigger>
              <SelectContent className="max-h-60 border-white/10 bg-[#1C1C1F] text-zinc-200">
                <SelectItem value="none">Pick a contact…</SelectItem>
                {contacts.filter((c) => c.mobile || c.phone).map((c) => (
                  <SelectItem key={c.id} value={c.id}>
                    {`${c.first_name || ""} ${c.last_name || ""}`.trim() || c.business_name} · {c.mobile || c.phone}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          ) : (
            <input data-testid="wa-simulate-phone-input" className={inputCls} placeholder="04xx xxx xxx"
              value={phone} onChange={(e) => setPhone(e.target.value)} />
          )}
          <div>
            <label className={labelCls}>Topic</label>
            <textarea data-testid="wa-simulate-topic-input" rows={2}
              className="w-full rounded-md border border-zinc-800 bg-zinc-900 px-3 py-2 text-sm text-zinc-200 focus:border-zinc-400 focus:outline-none"
              placeholder="e.g. asking if their tax return is ready" value={topic} onChange={(e) => setTopic(e.target.value)} />
          </div>
          <div className="flex justify-end">
            <button data-testid="wa-simulate-submit-button" onClick={submit} disabled={sending}
              className="h-9 rounded-md bg-emerald-500 px-4 text-sm font-medium text-zinc-950 transition-colors duration-150 hover:bg-emerald-400 disabled:opacity-60">
              {sending ? "Generating…" : "Simulate message"}
            </button>
          </div>
        </div>
      </DialogContent>
    </Dialog>
  );
};
