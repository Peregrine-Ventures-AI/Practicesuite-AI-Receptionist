import { useCallback, useEffect, useState } from "react";
import { Plus, PencilSimple, Trash, CaretUp, CaretDown } from "@phosphor-icons/react";
import { toast } from "sonner";
import api, { formatApiError } from "../lib/api";
import { useAuth } from "../context/AuthContext";
import { Chip } from "../components/CallBadges";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "../components/ui/tabs";
import {
  Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription,
} from "../components/ui/dialog";
import {
  Select, SelectContent, SelectItem, SelectTrigger, SelectValue,
} from "../components/ui/select";

const MANAGER_ROLES = ["super_admin", "practice_admin", "reception_manager"];
const ADMIN_ROLES = ["super_admin", "practice_admin"];
const inputCls = "h-9 w-full rounded-md border border-zinc-800 bg-zinc-900 px-3 text-sm text-zinc-200 focus:border-zinc-400 focus:outline-none";
const labelCls = "mb-1 block text-xs font-medium uppercase tracking-[0.12em] text-zinc-500";
const selectCls = "h-9 w-full border-zinc-800 bg-zinc-900 text-sm text-zinc-200 focus:ring-0 focus:border-zinc-400";
const tabTrigger = "rounded-md px-4 py-1.5 text-sm data-[state=active]:bg-white/10 data-[state=active]:text-white text-zinc-500";

const TRIGGER_LABELS = { call_category: "Call category", keyword: "Keyword", caller_type: "Caller type", after_hours: "After hours" };
const ACTION_LABELS = {
  escalate_to_role: "Escalate to role", escalate_to_assigned_accountant: "Escalate to assigned accountant",
  take_message: "Take message", book_appointment: "Book appointment", answer_from_kb: "Answer from KB only",
  set_priority: "Set priority", create_urgent_task: "Create urgent task", use_script: "Use script",
};
const CATEGORIES = ["new_client_enquiry", "existing_client_enquiry", "tax_return_appointment", "bas_appointment",
  "bookkeeping_enquiry", "payroll_enquiry", "smsf_enquiry", "compliance_enquiry", "ato_debt_enquiry",
  "document_request", "invoice_payment_enquiry", "complaint", "urgent_matter", "supplier_call", "spam", "other"];

function ScriptFormDialog({ open, onOpenChange, script, onSaved }) {
  const [form, setForm] = useState({});
  useEffect(() => {
    if (open) setForm(script ? { ...script } : { name: "", trigger_context: "", script_text: "", status: "active" });
  }, [open, script]);
  const set = (k, v) => setForm((f) => ({ ...f, [k]: v }));

  const submit = async () => {
    if (!form.name?.trim() || !form.script_text?.trim()) return toast.error("Name and script text are required");
    const payload = { name: form.name.trim(), trigger_context: form.trigger_context || "", script_text: form.script_text, status: form.status };
    try {
      if (script) await api.put(`/scripts/${script.id}`, payload);
      else await api.post("/scripts", payload);
      toast.success(script ? "Script updated" : "Script created");
      onSaved();
      onOpenChange(false);
    } catch (err) {
      toast.error(formatApiError(err.response?.data?.detail) || "Save failed");
    }
  };

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-lg border-white/10 bg-[#141416] text-zinc-200" data-testid="script-form-dialog">
        <DialogHeader>
          <DialogTitle className="font-heading text-lg font-medium tracking-tight">{script ? "Edit script" : "New script"}</DialogTitle>
          <DialogDescription className="text-xs text-zinc-500">Scripts guide the AI's tone and wording in matching situations.</DialogDescription>
        </DialogHeader>
        <div className="space-y-4">
          <div>
            <label className={labelCls}>Name</label>
            <input data-testid="script-name-input" className={inputCls} value={form.name || ""} onChange={(e) => set("name", e.target.value)} />
          </div>
          <div>
            <label className={labelCls}>Trigger context (keywords the situation matches on)</label>
            <input data-testid="script-trigger-input" className={inputCls} value={form.trigger_context || ""}
              onChange={(e) => set("trigger_context", e.target.value)} placeholder="e.g. complaint, unhappy, dispute" />
          </div>
          <div>
            <label className={labelCls}>Script text</label>
            <textarea data-testid="script-text-input" rows={5}
              className="w-full rounded-md border border-zinc-800 bg-zinc-900 p-3 text-sm text-zinc-200 focus:border-zinc-400 focus:outline-none"
              value={form.script_text || ""} onChange={(e) => set("script_text", e.target.value)} />
          </div>
          <button data-testid="script-status-toggle" onClick={() => set("status", form.status === "active" ? "inactive" : "active")}
            className={`h-8 rounded-md border px-3 text-xs transition-colors duration-150 ${
              form.status === "active" ? "border-emerald-400/50 bg-emerald-400/10 text-emerald-400" : "border-white/10 text-zinc-500"}`}>
            {form.status === "active" ? "Active — injected into calls" : "Inactive"}
          </button>
          <div className="flex justify-end gap-2">
            <button onClick={() => onOpenChange(false)} className="h-9 rounded-md border border-white/10 px-4 text-sm text-zinc-300 transition-colors duration-150 hover:bg-white/5">Cancel</button>
            <button data-testid="script-save-button" onClick={submit}
              className="h-9 rounded-md bg-zinc-50 px-4 text-sm font-medium text-zinc-950 transition-colors duration-150 hover:bg-white">Save script</button>
          </div>
        </div>
      </DialogContent>
    </Dialog>
  );
}

function RuleFormDialog({ open, onOpenChange, rule, scripts, onSaved }) {
  const [form, setForm] = useState({});
  useEffect(() => {
    if (open) setForm(rule ? { ...rule, action_params: { ...(rule.action_params || {}) } }
      : { name: "", trigger_type: "call_category", trigger_value: "", condition_description: "", action: "take_message", action_params: {}, status: "active" });
  }, [open, rule]);
  const set = (k, v) => setForm((f) => ({ ...f, [k]: v }));
  const setParam = (k, v) => setForm((f) => ({ ...f, action_params: { ...f.action_params, [k]: v } }));

  const submit = async () => {
    if (!form.name?.trim()) return toast.error("Name is required");
    if (form.trigger_type !== "after_hours" && !form.trigger_value?.trim()) return toast.error("Trigger value is required");
    const payload = {
      name: form.name.trim(), trigger_type: form.trigger_type, trigger_value: form.trigger_value || "",
      condition_description: form.condition_description || "", action: form.action,
      action_params: form.action_params || {}, status: form.status,
    };
    try {
      if (rule) await api.put(`/rules/${rule.id}`, payload);
      else await api.post("/rules", payload);
      toast.success(rule ? "Rule updated" : "Rule created");
      onSaved();
      onOpenChange(false);
    } catch (err) {
      toast.error(formatApiError(err.response?.data?.detail) || "Save failed");
    }
  };

  const needsRole = ["escalate_to_role", "create_urgent_task"].includes(form.action);
  const needsPriority = ["set_priority", "escalate_to_role"].includes(form.action);

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-h-[90vh] max-w-lg overflow-y-auto border-white/10 bg-[#141416] text-zinc-200" data-testid="rule-form-dialog">
        <DialogHeader>
          <DialogTitle className="font-heading text-lg font-medium tracking-tight">{rule ? "Edit rule" : "New rule"}</DialogTitle>
          <DialogDescription className="text-xs text-zinc-500">Rules are injected as AI directives and enforced on the call record afterwards.</DialogDescription>
        </DialogHeader>
        <div className="space-y-4">
          <div>
            <label className={labelCls}>Name</label>
            <input data-testid="rule-name-input" className={inputCls} value={form.name || ""} onChange={(e) => set("name", e.target.value)} />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className={labelCls}>Trigger</label>
              <Select value={form.trigger_type} onValueChange={(v) => set("trigger_type", v)}>
                <SelectTrigger data-testid="rule-trigger-select" className={selectCls}><SelectValue /></SelectTrigger>
                <SelectContent className="border-white/10 bg-[#1C1C1F] text-zinc-200">
                  {Object.entries(TRIGGER_LABELS).map(([k, l]) => <SelectItem key={k} value={k}>{l}</SelectItem>)}
                </SelectContent>
              </Select>
            </div>
            <div>
              <label className={labelCls}>Trigger value</label>
              {form.trigger_type === "call_category" ? (
                <Select value={form.trigger_value || CATEGORIES[0]} onValueChange={(v) => set("trigger_value", v)}>
                  <SelectTrigger data-testid="rule-trigger-value-select" className={selectCls}><SelectValue /></SelectTrigger>
                  <SelectContent className="max-h-60 border-white/10 bg-[#1C1C1F] text-zinc-200">
                    {CATEGORIES.map((c) => <SelectItem key={c} value={c}>{c.replace(/_/g, " ")}</SelectItem>)}
                  </SelectContent>
                </Select>
              ) : form.trigger_type === "caller_type" ? (
                <Select value={form.trigger_value || "unknown"} onValueChange={(v) => set("trigger_value", v)}>
                  <SelectTrigger data-testid="rule-trigger-value-select" className={selectCls}><SelectValue /></SelectTrigger>
                  <SelectContent className="border-white/10 bg-[#1C1C1F] text-zinc-200">
                    {["unknown", "client", "lead", "supplier"].map((c) => <SelectItem key={c} value={c}>{c}</SelectItem>)}
                  </SelectContent>
                </Select>
              ) : (
                <input data-testid="rule-trigger-value-input" className={inputCls} value={form.trigger_value || ""}
                  onChange={(e) => set("trigger_value", e.target.value)}
                  placeholder={form.trigger_type === "keyword" ? "comma, separated, keywords" : "n/a"}
                  disabled={form.trigger_type === "after_hours"} />
              )}
            </div>
          </div>
          <div>
            <label className={labelCls}>Condition description</label>
            <input data-testid="rule-condition-input" className={inputCls} value={form.condition_description || ""}
              onChange={(e) => set("condition_description", e.target.value)} placeholder="Human-readable note about when this applies" />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className={labelCls}>Action</label>
              <Select value={form.action} onValueChange={(v) => set("action", v)}>
                <SelectTrigger data-testid="rule-action-select" className={selectCls}><SelectValue /></SelectTrigger>
                <SelectContent className="max-h-60 border-white/10 bg-[#1C1C1F] text-zinc-200">
                  {Object.entries(ACTION_LABELS).map(([k, l]) => <SelectItem key={k} value={k}>{l}</SelectItem>)}
                </SelectContent>
              </Select>
            </div>
            {needsRole && (
              <div>
                <label className={labelCls}>Target role</label>
                <Select value={form.action_params?.role || "practice_admin"} onValueChange={(v) => setParam("role", v)}>
                  <SelectTrigger data-testid="rule-role-select" className={selectCls}><SelectValue /></SelectTrigger>
                  <SelectContent className="border-white/10 bg-[#1C1C1F] text-zinc-200">
                    {["practice_admin", "reception_manager", "accountant"].map((r) => (
                      <SelectItem key={r} value={r}>{r.replace(/_/g, " ")}</SelectItem>))}
                  </SelectContent>
                </Select>
              </div>
            )}
            {needsPriority && (
              <div>
                <label className={labelCls}>Forced priority</label>
                <Select value={form.action_params?.priority || "high"} onValueChange={(v) => setParam("priority", v)}>
                  <SelectTrigger data-testid="rule-priority-select" className={selectCls}><SelectValue /></SelectTrigger>
                  <SelectContent className="border-white/10 bg-[#1C1C1F] text-zinc-200">
                    {["normal", "high", "urgent"].map((p) => <SelectItem key={p} value={p}>{p}</SelectItem>)}
                  </SelectContent>
                </Select>
              </div>
            )}
            {form.action === "use_script" && (
              <div>
                <label className={labelCls}>Script</label>
                <Select value={form.action_params?.script_name || ""} onValueChange={(v) => setParam("script_name", v)}>
                  <SelectTrigger data-testid="rule-script-select" className={selectCls}><SelectValue placeholder="Pick script…" /></SelectTrigger>
                  <SelectContent className="max-h-60 border-white/10 bg-[#1C1C1F] text-zinc-200">
                    {scripts.map((s) => <SelectItem key={s.id} value={s.name}>{s.name}</SelectItem>)}
                  </SelectContent>
                </Select>
              </div>
            )}
          </div>
          <button data-testid="rule-status-toggle" onClick={() => set("status", form.status === "active" ? "inactive" : "active")}
            className={`h-8 rounded-md border px-3 text-xs transition-colors duration-150 ${
              form.status === "active" ? "border-emerald-400/50 bg-emerald-400/10 text-emerald-400" : "border-white/10 text-zinc-500"}`}>
            {form.status === "active" ? "Active — enforced on calls" : "Inactive"}
          </button>
          <div className="flex justify-end gap-2">
            <button onClick={() => onOpenChange(false)} className="h-9 rounded-md border border-white/10 px-4 text-sm text-zinc-300 transition-colors duration-150 hover:bg-white/5">Cancel</button>
            <button data-testid="rule-save-button" onClick={submit}
              className="h-9 rounded-md bg-zinc-50 px-4 text-sm font-medium text-zinc-950 transition-colors duration-150 hover:bg-white">Save rule</button>
          </div>
        </div>
      </DialogContent>
    </Dialog>
  );
}

export default function ScriptsRulesPage() {
  const { user } = useAuth();
  const [scripts, setScripts] = useState([]);
  const [rules, setRules] = useState([]);
  const [scriptForm, setScriptForm] = useState({ open: false, script: null });
  const [ruleForm, setRuleForm] = useState({ open: false, rule: null });

  const canEditScripts = MANAGER_ROLES.includes(user.role);
  const canEditRules = ADMIN_ROLES.includes(user.role);

  const load = useCallback(() => {
    api.get("/scripts").then((r) => setScripts(r.data)).catch(() => {});
    api.get("/rules").then((r) => setRules(r.data)).catch(() => {});
  }, []);
  useEffect(() => { load(); }, [load]);

  const toggleScript = async (s) => {
    await api.put(`/scripts/${s.id}`, { status: s.status === "active" ? "inactive" : "active" });
    load();
  };
  const deleteScript = async (s) => {
    await api.delete(`/scripts/${s.id}`);
    toast.success("Script deleted");
    load();
  };
  const toggleRule = async (r) => {
    await api.put(`/rules/${r.id}`, { status: r.status === "active" ? "inactive" : "active" });
    load();
  };
  const deleteRule = async (r) => {
    await api.delete(`/rules/${r.id}`);
    toast.success("Rule deleted");
    load();
  };

  const moveRule = async (index, dir) => {
    const next = index + dir;
    if (next < 0 || next >= rules.length) return;
    const reordered = [...rules];
    [reordered[index], reordered[next]] = [reordered[next], reordered[index]];
    setRules(reordered.map((r, i) => ({ ...r, priority_order: i + 1 })));
    try {
      const { data } = await api.post("/rules/reorder", { ordered_ids: reordered.map((r) => r.id) });
      setRules(data);
    } catch {
      toast.error("Reorder failed");
      load();
    }
  };

  const describeTrigger = (r) => `${TRIGGER_LABELS[r.trigger_type]}${r.trigger_value ? `: ${r.trigger_value.replace(/_/g, " ")}` : ""}`;
  const describeAction = (r) => {
    const p = r.action_params || {};
    let s = ACTION_LABELS[r.action] || r.action;
    if (p.role) s += ` → ${p.role.replace(/_/g, " ")}`;
    if (p.priority) s += ` (${p.priority})`;
    if (p.script_name) s += ` → ${p.script_name}`;
    return s;
  };

  return (
    <div className="px-8 py-8" data-testid="scripts-rules-page">
      <h1 className="font-heading text-3xl font-medium tracking-tight">Scripts & Rules</h1>
      <p className="mt-1 text-sm text-zinc-500">How the AI receptionist speaks and behaves. Rules are enforced on every call, in priority order.</p>

      <Tabs defaultValue="scripts" className="mt-6">
        <TabsList className="h-10 gap-1 rounded-md border border-white/10 bg-transparent p-1">
          <TabsTrigger data-testid="tab-scripts" value="scripts" className={tabTrigger}>Scripts <span className="ml-1.5 font-mono-data text-[10px] text-zinc-500">{scripts.length}</span></TabsTrigger>
          <TabsTrigger data-testid="tab-rules" value="rules" className={tabTrigger}>Rules <span className="ml-1.5 font-mono-data text-[10px] text-zinc-500">{rules.length}</span></TabsTrigger>
        </TabsList>

        <TabsContent value="scripts" className="mt-5">
          {canEditScripts && (
            <button data-testid="script-new-button" onClick={() => setScriptForm({ open: true, script: null })}
              className="mb-4 flex h-8 items-center gap-1.5 rounded-md bg-emerald-500 px-3 text-xs font-medium text-zinc-950 transition-colors duration-150 hover:bg-emerald-400">
              <Plus size={13} weight="bold" /> New script
            </button>
          )}
          <div className="space-y-2">
            {scripts.map((s) => (
              <div key={s.id} className="rounded-md border border-white/10 bg-[#141416] px-4 py-3" data-testid={`script-row-${s.id}`}>
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <span className="text-sm text-zinc-200">{s.name}</span>
                    <button data-testid={`script-toggle-${s.id}`} onClick={() => canEditScripts && toggleScript(s)} className="cursor-pointer">
                      <Chip tone={s.status === "active" ? "emerald" : "dim"}>{s.status}</Chip>
                    </button>
                  </div>
                  {canEditScripts && (
                    <div className="flex gap-1.5">
                      <button data-testid={`script-edit-${s.id}`} onClick={() => setScriptForm({ open: true, script: s })}
                        className="flex h-7 w-7 items-center justify-center rounded-md border border-white/10 text-zinc-400 transition-colors duration-150 hover:bg-white/5 hover:text-white"><PencilSimple size={13} /></button>
                      <button data-testid={`script-delete-${s.id}`} onClick={() => deleteScript(s)}
                        className="flex h-7 w-7 items-center justify-center rounded-md border border-red-500/30 text-red-400 transition-colors duration-150 hover:bg-red-500/10"><Trash size={13} /></button>
                    </div>
                  )}
                </div>
                <p className="mt-1.5 text-xs italic text-zinc-400">"{s.script_text}"</p>
                {s.trigger_context && <p className="mt-1 font-mono-data text-[9px] uppercase tracking-[0.1em] text-zinc-600">triggers: {s.trigger_context}</p>}
              </div>
            ))}
          </div>
        </TabsContent>

        <TabsContent value="rules" className="mt-5">
          {canEditRules ? (
            <button data-testid="rule-new-button" onClick={() => setRuleForm({ open: true, rule: null })}
              className="mb-4 flex h-8 items-center gap-1.5 rounded-md bg-emerald-500 px-3 text-xs font-medium text-zinc-950 transition-colors duration-150 hover:bg-emerald-400">
              <Plus size={13} weight="bold" /> New rule
            </button>
          ) : (
            <p className="mb-4 text-xs text-zinc-600">Rules are managed by practice admins — shown read-only.</p>
          )}
          <div className="space-y-2" data-testid="rules-list">
            {rules.map((r, i) => (
              <div key={r.id} className="flex items-center gap-3 rounded-md border border-white/10 bg-[#141416] px-4 py-3" data-testid={`rule-row-${r.id}`}>
                {canEditRules && (
                  <div className="flex flex-col gap-0.5">
                    <button data-testid={`rule-up-${r.id}`} disabled={i === 0} onClick={() => moveRule(i, -1)}
                      className="flex h-5 w-5 items-center justify-center rounded text-zinc-500 transition-colors duration-150 hover:bg-white/10 hover:text-white disabled:opacity-30"><CaretUp size={12} /></button>
                    <button data-testid={`rule-down-${r.id}`} disabled={i === rules.length - 1} onClick={() => moveRule(i, 1)}
                      className="flex h-5 w-5 items-center justify-center rounded text-zinc-500 transition-colors duration-150 hover:bg-white/10 hover:text-white disabled:opacity-30"><CaretDown size={12} /></button>
                  </div>
                )}
                <span className="w-6 shrink-0 font-mono-data text-xs text-zinc-600">#{r.priority_order}</span>
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="text-sm text-zinc-200">{r.name}</span>
                    <button data-testid={`rule-toggle-${r.id}`} onClick={() => canEditRules && toggleRule(r)} className="cursor-pointer">
                      <Chip tone={r.status === "active" ? "emerald" : "dim"}>{r.status}</Chip>
                    </button>
                  </div>
                  <p className="mt-1 text-xs text-zinc-500">
                    <span className="text-zinc-400">IF</span> {describeTrigger(r)} <span className="text-zinc-400">THEN</span> <span className="text-amber-400/90">{describeAction(r)}</span>
                  </p>
                  {r.condition_description && <p className="mt-0.5 text-[11px] text-zinc-600">{r.condition_description}</p>}
                </div>
                {canEditRules && (
                  <div className="flex shrink-0 gap-1.5">
                    <button data-testid={`rule-edit-${r.id}`} onClick={() => setRuleForm({ open: true, rule: r })}
                      className="flex h-7 w-7 items-center justify-center rounded-md border border-white/10 text-zinc-400 transition-colors duration-150 hover:bg-white/5 hover:text-white"><PencilSimple size={13} /></button>
                    <button data-testid={`rule-delete-${r.id}`} onClick={() => deleteRule(r)}
                      className="flex h-7 w-7 items-center justify-center rounded-md border border-red-500/30 text-red-400 transition-colors duration-150 hover:bg-red-500/10"><Trash size={13} /></button>
                  </div>
                )}
              </div>
            ))}
          </div>
        </TabsContent>
      </Tabs>

      <ScriptFormDialog open={scriptForm.open} onOpenChange={(v) => setScriptForm({ ...scriptForm, open: v })} script={scriptForm.script} onSaved={load} />
      <RuleFormDialog open={ruleForm.open} onOpenChange={(v) => setRuleForm({ ...ruleForm, open: v })} rule={ruleForm.rule} scripts={scripts} onSaved={load} />
    </div>
  );
}
