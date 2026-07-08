import { useEffect, useState } from "react";
import { Plus, Trash } from "@phosphor-icons/react";
import { toast } from "sonner";
import api, { formatApiError } from "../../lib/api";
import { Checkbox } from "../ui/checkbox";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "../ui/select";

export const inputCls =
  "h-9 w-full rounded-md border border-zinc-800 bg-zinc-900 px-3 text-sm text-zinc-200 focus:border-zinc-400 focus:outline-none";
export const labelCls = "mb-1 block text-xs font-medium uppercase tracking-[0.12em] text-zinc-500";
export const selectCls = "h-9 w-full border-zinc-800 bg-zinc-900 text-sm text-zinc-200 focus:ring-0 focus:border-zinc-400";
export const cardCls = "rounded-md border border-white/10 bg-[#141416] p-5";
export const saveBtnCls =
  "h-9 rounded-md bg-emerald-500 px-4 text-sm font-medium text-zinc-950 transition-colors duration-150 hover:bg-emerald-400 disabled:opacity-60";

const DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"];

export const ProfileTab = () => {
  const [form, setForm] = useState(null);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    api.get("/settings/profile").then((r) => setForm(r.data)).catch(() => {});
  }, []);

  if (!form) return <p className="font-mono-data text-[10px] uppercase tracking-[0.15em] text-zinc-600">// loading</p>;

  const set = (key) => (e) => setForm((f) => ({ ...f, [key]: e.target.value }));
  const setDay = (day, patch) =>
    setForm((f) => ({ ...f, opening_hours_detail: { ...f.opening_hours_detail, [day]: { ...f.opening_hours_detail[day], ...patch } } }));

  const save = async () => {
    if (!form.name?.trim()) return toast.error("Practice name is required");
    setSaving(true);
    try {
      const { data } = await api.put("/settings/profile", form);
      setForm(data);
      toast.success("Practice profile saved");
    } catch (err) {
      toast.error(formatApiError(err.response?.data?.detail) || "Save failed");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="space-y-5" data-testid="settings-profile-tab">
      <div className={cardCls}>
        <div className="grid grid-cols-2 gap-4">
          {[["name", "Practice name"], ["trading_name", "Trading name"], ["abn", "ABN"], ["phone", "Phone"],
            ["email", "Email"], ["website", "Website"]].map(([k, l]) => (
            <div key={k}>
              <label className={labelCls}>{l}</label>
              <input data-testid={`profile-${k}-input`} className={inputCls} value={form[k] || ""} onChange={set(k)} />
            </div>
          ))}
          <div className="col-span-2">
            <label className={labelCls}>Address</label>
            <input data-testid="profile-address-input" className={inputCls} value={form.address || ""} onChange={set("address")} />
          </div>
          <div>
            <label className={labelCls}>Timezone</label>
            <Select value={form.timezone} onValueChange={(v) => setForm((f) => ({ ...f, timezone: v }))}>
              <SelectTrigger data-testid="profile-timezone-select" className={selectCls}><SelectValue /></SelectTrigger>
              <SelectContent className="border-white/10 bg-[#1C1C1F] text-zinc-200">
                {["Australia/Sydney", "Australia/Melbourne", "Australia/Brisbane", "Australia/Adelaide",
                  "Australia/Perth", "Australia/Hobart", "Australia/Darwin"].map((tz) => (
                  <SelectItem key={tz} value={tz}>{tz}</SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
          <div>
            <label className={labelCls}>After-hours behaviour</label>
            <Select value={form.after_hours_behaviour} onValueChange={(v) => setForm((f) => ({ ...f, after_hours_behaviour: v }))}>
              <SelectTrigger data-testid="profile-afterhours-select" className={selectCls}><SelectValue /></SelectTrigger>
              <SelectContent className="border-white/10 bg-[#1C1C1F] text-zinc-200">
                <SelectItem value="take_message">Take a message</SelectItem>
                <SelectItem value="voicemail_with_callback">Voicemail with callback</SelectItem>
                <SelectItem value="after_hours_script">Use the after-hours script</SelectItem>
              </SelectContent>
            </Select>
          </div>
        </div>
      </div>

      <div className={cardCls}>
        <p className={labelCls}>Opening hours</p>
        <div className="space-y-1.5" data-testid="profile-opening-hours">
          {DAYS.map((day) => {
            const v = form.opening_hours_detail[day] || {};
            return (
              <div key={day} className="flex items-center gap-3">
                <span className="w-24 text-sm capitalize text-zinc-300">{day}</span>
                <label className="flex items-center gap-1.5 text-xs text-zinc-500">
                  <Checkbox checked={!v.closed} data-testid={`hours-${day}-open-toggle`}
                    onCheckedChange={(c) => setDay(day, { closed: !c, ...(c && !v.open ? { open: "08:30", close: "17:30" } : {}) })}
                    className="border-zinc-700 data-[state=checked]:bg-emerald-500 data-[state=checked]:border-emerald-500" />
                  open
                </label>
                {!v.closed && (
                  <>
                    <input type="time" data-testid={`hours-${day}-open`} className="h-8 rounded-md border border-zinc-800 bg-zinc-900 px-2 text-xs text-zinc-200 focus:border-zinc-400 focus:outline-none"
                      value={v.open || ""} onChange={(e) => setDay(day, { open: e.target.value })} />
                    <span className="text-xs text-zinc-600">to</span>
                    <input type="time" data-testid={`hours-${day}-close`} className="h-8 rounded-md border border-zinc-800 bg-zinc-900 px-2 text-xs text-zinc-200 focus:border-zinc-400 focus:outline-none"
                      value={v.close || ""} onChange={(e) => setDay(day, { close: e.target.value })} />
                  </>
                )}
              </div>
            );
          })}
        </div>
      </div>

      <div className={cardCls}>
        <p className={labelCls}>Public holidays (office closed)</p>
        <div className="space-y-1.5" data-testid="profile-holidays">
          {(form.public_holidays || []).map((h, i) => (
            <div key={i} className="flex items-center gap-2">
              <input type="date" className="h-8 rounded-md border border-zinc-800 bg-zinc-900 px-2 text-xs text-zinc-200 focus:border-zinc-400 focus:outline-none"
                value={h.date || ""} onChange={(e) => setForm((f) => {
                  const list = [...f.public_holidays]; list[i] = { ...list[i], date: e.target.value };
                  return { ...f, public_holidays: list };
                })} />
              <input className="h-8 w-56 rounded-md border border-zinc-800 bg-zinc-900 px-2 text-xs text-zinc-200 placeholder:text-zinc-600 focus:border-zinc-400 focus:outline-none"
                placeholder="Name (e.g. Australia Day)" value={h.name || ""} onChange={(e) => setForm((f) => {
                  const list = [...f.public_holidays]; list[i] = { ...list[i], name: e.target.value };
                  return { ...f, public_holidays: list };
                })} />
              <button data-testid={`holiday-remove-${i}`} onClick={() => setForm((f) => ({ ...f, public_holidays: f.public_holidays.filter((_, x) => x !== i) }))}
                className="text-zinc-600 transition-colors duration-150 hover:text-red-400"><Trash size={13} /></button>
            </div>
          ))}
        </div>
        <button data-testid="holiday-add-button" onClick={() => setForm((f) => ({ ...f, public_holidays: [...(f.public_holidays || []), { date: "", name: "" }] }))}
          className="mt-2 flex h-7 items-center gap-1 rounded-md border border-white/10 px-2.5 text-[11px] text-zinc-400 transition-colors duration-150 hover:bg-white/5">
          <Plus size={11} /> Add holiday
        </button>
      </div>

      <button data-testid="profile-save-button" onClick={save} disabled={saving} className={saveBtnCls}>
        {saving ? "Saving…" : "Save profile"}
      </button>
    </div>
  );
};
