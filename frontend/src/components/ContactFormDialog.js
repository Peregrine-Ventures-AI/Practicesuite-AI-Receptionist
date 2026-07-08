import { useEffect, useState } from "react";
import { toast } from "sonner";
import api, { formatApiError } from "../lib/api";
import {
  Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription, DialogFooter,
} from "./ui/dialog";
import {
  Select, SelectContent, SelectItem, SelectTrigger, SelectValue,
} from "./ui/select";

const EMPTY = {
  first_name: "", last_name: "", business_name: "", abn: "", acn: "",
  phone: "", mobile: "", email: "", contact_type: "lead",
  client_status: "prospect", entity_type: "individual",
  spouse_partner_id: null, assigned_accountant_id: null,
  preferred_contact_method: "phone", notes: "",
};

const inputCls =
  "h-9 w-full rounded-md border border-zinc-800 bg-zinc-900 px-3 text-sm text-zinc-200 focus:border-zinc-400 focus:outline-none";
const labelCls = "mb-1 block text-xs font-medium uppercase tracking-[0.12em] text-zinc-500";
const selectCls = "h-9 border-zinc-800 bg-zinc-900 text-sm text-zinc-200 focus:ring-0 focus:border-zinc-400";

function Field({ label, children }) {
  return (
    <div>
      <label className={labelCls}>{label}</label>
      {children}
    </div>
  );
}

export const ContactFormDialog = ({ open, onOpenChange, contact, onSaved }) => {
  const [form, setForm] = useState(EMPTY);
  const [contacts, setContacts] = useState([]);
  const [staff, setStaff] = useState([]);
  const [saving, setSaving] = useState(false);
  const isEdit = Boolean(contact?.id);

  useEffect(() => {
    if (open) {
      setForm(contact ? { ...EMPTY, ...contact } : EMPTY);
      api.get("/contacts", { params: { limit: 100 } }).then((r) => setContacts(r.data.items));
      api.get("/users").then((r) => setStaff(r.data.filter((u) => u.role !== "super_admin")));
    }
  }, [open, contact]);

  const set = (key) => (e) => setForm((f) => ({ ...f, [key]: e.target.value }));
  const setSel = (key) => (v) => setForm((f) => ({ ...f, [key]: v === "none" ? null : v }));

  const submit = async (e) => {
    e.preventDefault();
    setSaving(true);
    try {
      const payload = { ...form };
      ["created_at", "updated_at", "id", "practice_id", "phone_normalized", "mobile_normalized",
        "full_name_lower", "business_name_lower", "email_lower"].forEach((k) => delete payload[k]);
      Object.keys(payload).forEach((k) => {
        if (payload[k] === "") payload[k] = null;
      });
      if (isEdit) {
        await api.put(`/contacts/${contact.id}`, payload);
        toast.success("Contact updated");
      } else {
        await api.post("/contacts", payload);
        toast.success("Contact created");
      }
      onOpenChange(false);
      onSaved?.();
    } catch (err) {
      toast.error(formatApiError(err.response?.data?.detail) || "Failed to save contact");
    } finally {
      setSaving(false);
    }
  };

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-h-[90vh] max-w-2xl overflow-y-auto border-white/10 bg-[#141416] text-zinc-200">
        <DialogHeader>
          <DialogTitle className="font-heading text-lg font-medium tracking-tight">
            {isEdit ? "Edit contact" : "New contact"}
          </DialogTitle>
          <DialogDescription className="text-xs text-zinc-500">
            {isEdit ? "Update this contact's details." : "Add a client, lead or supplier to the practice."}
          </DialogDescription>
        </DialogHeader>
        <form onSubmit={submit} className="space-y-4" data-testid="contact-form">
          <div className="grid grid-cols-2 gap-3">
            <Field label="First name">
              <input data-testid="contact-first-name-input" className={inputCls} value={form.first_name || ""} onChange={set("first_name")} />
            </Field>
            <Field label="Last name">
              <input data-testid="contact-last-name-input" className={inputCls} value={form.last_name || ""} onChange={set("last_name")} />
            </Field>
          </div>
          <Field label="Business name">
            <input data-testid="contact-business-name-input" className={inputCls} value={form.business_name || ""} onChange={set("business_name")} />
          </Field>
          <div className="grid grid-cols-2 gap-3">
            <Field label="ABN">
              <input data-testid="contact-abn-input" className={inputCls} value={form.abn || ""} onChange={set("abn")} />
            </Field>
            <Field label="ACN">
              <input className={inputCls} value={form.acn || ""} onChange={set("acn")} />
            </Field>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <Field label="Phone">
              <input data-testid="contact-phone-input" className={inputCls} value={form.phone || ""} onChange={set("phone")} />
            </Field>
            <Field label="Mobile">
              <input data-testid="contact-mobile-input" className={inputCls} value={form.mobile || ""} onChange={set("mobile")} />
            </Field>
          </div>
          <Field label="Email">
            <input data-testid="contact-email-input" type="email" className={inputCls} value={form.email || ""} onChange={set("email")} />
          </Field>
          <div className="grid grid-cols-3 gap-3">
            <Field label="Type">
              <Select value={form.contact_type} onValueChange={setSel("contact_type")}>
                <SelectTrigger data-testid="contact-type-select" className={selectCls}><SelectValue /></SelectTrigger>
                <SelectContent className="border-white/10 bg-[#1C1C1F] text-zinc-200">
                  {["client", "lead", "supplier", "unknown"].map((v) => (
                    <SelectItem key={v} value={v}>{v}</SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </Field>
            <Field label="Status">
              <Select value={form.client_status} onValueChange={setSel("client_status")}>
                <SelectTrigger data-testid="contact-status-select" className={selectCls}><SelectValue /></SelectTrigger>
                <SelectContent className="border-white/10 bg-[#1C1C1F] text-zinc-200">
                  {["active", "prospect", "inactive", "archived"].map((v) => (
                    <SelectItem key={v} value={v}>{v}</SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </Field>
            <Field label="Entity type">
              <Select value={form.entity_type} onValueChange={setSel("entity_type")}>
                <SelectTrigger data-testid="contact-entity-select" className={selectCls}><SelectValue /></SelectTrigger>
                <SelectContent className="border-white/10 bg-[#1C1C1F] text-zinc-200">
                  {["individual", "company", "sole_trader", "trust", "partnership", "smsf"].map((v) => (
                    <SelectItem key={v} value={v}>{v.replace("_", " ")}</SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </Field>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <Field label="Spouse / partner">
              <Select value={form.spouse_partner_id || "none"} onValueChange={setSel("spouse_partner_id")}>
                <SelectTrigger data-testid="contact-spouse-select" className={selectCls}><SelectValue /></SelectTrigger>
                <SelectContent className="max-h-60 border-white/10 bg-[#1C1C1F] text-zinc-200">
                  <SelectItem value="none">None</SelectItem>
                  {contacts
                    .filter((c) => c.id !== contact?.id && (c.first_name || c.last_name))
                    .map((c) => (
                      <SelectItem key={c.id} value={c.id}>
                        {`${c.first_name || ""} ${c.last_name || ""}`.trim()}
                      </SelectItem>
                    ))}
                </SelectContent>
              </Select>
            </Field>
            <Field label="Assigned accountant">
              <Select value={form.assigned_accountant_id || "none"} onValueChange={setSel("assigned_accountant_id")}>
                <SelectTrigger data-testid="contact-accountant-select" className={selectCls}><SelectValue /></SelectTrigger>
                <SelectContent className="border-white/10 bg-[#1C1C1F] text-zinc-200">
                  <SelectItem value="none">None</SelectItem>
                  {staff.map((u) => (
                    <SelectItem key={u.id} value={u.id}>{u.name}{u.title ? ` — ${u.title}` : ""}</SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </Field>
          </div>
          <Field label="Preferred contact method">
            <Select value={form.preferred_contact_method} onValueChange={setSel("preferred_contact_method")}>
              <SelectTrigger data-testid="contact-method-select" className={selectCls}><SelectValue /></SelectTrigger>
              <SelectContent className="border-white/10 bg-[#1C1C1F] text-zinc-200">
                {["phone", "email", "sms", "whatsapp"].map((v) => (
                  <SelectItem key={v} value={v}>{v}</SelectItem>
                ))}
              </SelectContent>
            </Select>
          </Field>
          <Field label="Notes">
            <textarea
              data-testid="contact-notes-input"
              rows={3}
              className="w-full rounded-md border border-zinc-800 bg-zinc-900 px-3 py-2 text-sm text-zinc-200 focus:border-zinc-400 focus:outline-none"
              value={form.notes || ""}
              onChange={set("notes")}
            />
          </Field>
          <DialogFooter>
            <button
              type="button"
              onClick={() => onOpenChange(false)}
              className="h-9 rounded-md border border-white/10 px-4 text-sm text-zinc-300 transition-colors duration-150 hover:bg-white/5"
            >
              Cancel
            </button>
            <button
              data-testid="contact-form-submit-button"
              type="submit"
              disabled={saving}
              className="h-9 rounded-md bg-zinc-50 px-4 text-sm font-medium text-zinc-950 transition-colors duration-150 hover:bg-white disabled:opacity-60"
            >
              {saving ? "Saving…" : isEdit ? "Save changes" : "Create contact"}
            </button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
};
