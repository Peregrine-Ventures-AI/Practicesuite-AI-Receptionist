import { useCallback, useEffect, useState } from "react";
import { Plus, Trash } from "@phosphor-icons/react";
import { toast } from "sonner";
import api, { formatApiError } from "../../lib/api";
import { Checkbox } from "../ui/checkbox";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "../ui/select";
import { inputCls, labelCls, selectCls, cardCls, saveBtnCls } from "./ProfileTab";

const DAY_LABELS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];
const timeCls = "h-8 rounded-md border border-zinc-800 bg-zinc-900 px-2 text-xs text-zinc-200 focus:border-zinc-400 focus:outline-none";

export const AvailabilityTab = () => {
  const [users, setUsers] = useState([]);
  const [staffId, setStaffId] = useState(null);
  const [weekly, setWeekly] = useState(null); // {"0": [{start,end}], ...}
  const [blocks, setBlocks] = useState([]);
  const [saving, setSaving] = useState(false);
  const [newBlock, setNewBlock] = useState({ date: "", start_time: "", end_time: "", reason: "" });

  useEffect(() => {
    api.get("/users").then((r) => {
      const staff = r.data.filter((u) => u.role !== "super_admin");
      setUsers(staff);
      if (staff.length) setStaffId((s) => s || staff[0].id);
    }).catch(() => {});
  }, []);

  const load = useCallback(() => {
    if (!staffId) return;
    api.get("/availability").then((r) => {
      const mine = r.data.find((a) => a.staff_id === staffId);
      setWeekly(mine?.weekly || {});
    }).catch(() => {});
    api.get("/availability/blocks", { params: { staff_id: staffId } }).then((r) => setBlocks(r.data)).catch(() => {});
  }, [staffId]);
  useEffect(() => { load(); }, [load]);

  const setDay = (i, patch) =>
    setWeekly((w) => {
      const windows = w[String(i)] || [];
      if (patch === null) return { ...w, [String(i)]: [] };
      const win = windows[0] || { start: "09:00", end: "17:00" };
      return { ...w, [String(i)]: [{ ...win, ...patch }] };
    });

  const save = async () => {
    setSaving(true);
    try {
      await api.put(`/availability/${staffId}`, { weekly });
      toast.success("Availability saved — booking slots update immediately");
    } catch (err) {
      toast.error(formatApiError(err.response?.data?.detail) || "Save failed");
    } finally {
      setSaving(false);
    }
  };

  const addBlock = async () => {
    if (!newBlock.date) return toast.error("Pick a date for the block");
    try {
      await api.post("/availability/blocks", {
        staff_id: staffId, date: newBlock.date,
        start_time: newBlock.start_time || null, end_time: newBlock.end_time || null,
        reason: newBlock.reason || null,
      });
      setNewBlock({ date: "", start_time: "", end_time: "", reason: "" });
      toast.success("Block added");
      load();
    } catch (err) {
      toast.error(formatApiError(err.response?.data?.detail) || "Failed to add block");
    }
  };

  const removeBlock = async (id) => {
    try {
      await api.delete(`/availability/blocks/${id}`);
      load();
    } catch (err) {
      toast.error(formatApiError(err.response?.data?.detail) || "Delete failed");
    }
  };

  return (
    <div className="space-y-5" data-testid="settings-availability-tab">
      <div className="w-72">
        <label className={labelCls}>Staff member</label>
        <Select value={staffId || ""} onValueChange={setStaffId}>
          <SelectTrigger data-testid="availability-staff-select" className={selectCls}><SelectValue placeholder="Pick staff" /></SelectTrigger>
          <SelectContent className="border-white/10 bg-[#1C1C1F] text-zinc-200">
            {users.map((u) => <SelectItem key={u.id} value={u.id}>{u.name}</SelectItem>)}
          </SelectContent>
        </Select>
      </div>

      {weekly && (
        <div className={cardCls}>
          <p className={labelCls}>Weekly hours (drives the AI booking slot engine)</p>
          <div className="space-y-1.5" data-testid="availability-weekly-editor">
            {DAY_LABELS.map((label, i) => {
              const win = (weekly[String(i)] || [])[0];
              return (
                <div key={i} className="flex items-center gap-3">
                  <span className="w-24 text-sm text-zinc-300">{label}</span>
                  <label className="flex items-center gap-1.5 text-xs text-zinc-500">
                    <Checkbox checked={Boolean(win)} data-testid={`availability-day-${i}-toggle`}
                      onCheckedChange={(c) => setDay(i, c ? {} : null)}
                      className="border-zinc-700 data-[state=checked]:bg-emerald-500 data-[state=checked]:border-emerald-500" />
                    working
                  </label>
                  {win && (
                    <>
                      <input type="time" data-testid={`availability-day-${i}-start`} className={timeCls}
                        value={win.start || ""} onChange={(e) => setDay(i, { start: e.target.value })} />
                      <span className="text-xs text-zinc-600">to</span>
                      <input type="time" data-testid={`availability-day-${i}-end`} className={timeCls}
                        value={win.end || ""} onChange={(e) => setDay(i, { end: e.target.value })} />
                    </>
                  )}
                </div>
              );
            })}
          </div>
          <button data-testid="availability-save-button" onClick={save} disabled={saving} className={`mt-4 ${saveBtnCls}`}>
            {saving ? "Saving…" : "Save weekly hours"}
          </button>
        </div>
      )}

      <div className={cardCls}>
        <p className={labelCls}>Date blocks (leave, training, appointments held)</p>
        <div className="space-y-1.5" data-testid="availability-blocks-list">
          {blocks.map((b) => (
            <div key={b.id} className="flex items-center gap-3 text-sm">
              <span className="font-mono-data text-xs text-zinc-300">{b.date}</span>
              <span className="font-mono-data text-[10px] text-zinc-500">
                {b.start_time && b.end_time ? `${b.start_time}–${b.end_time}` : "all day"}
              </span>
              <span className="text-xs text-zinc-500">{b.reason || ""}</span>
              <button data-testid={`availability-block-delete-${b.id}`} onClick={() => removeBlock(b.id)}
                className="ml-auto text-zinc-600 transition-colors duration-150 hover:text-red-400"><Trash size={13} /></button>
            </div>
          ))}
          {blocks.length === 0 && <p className="text-xs text-zinc-600">No blocks for this staff member.</p>}
        </div>
        <div className="mt-3 flex flex-wrap items-end gap-2">
          <input type="date" data-testid="availability-block-date" className={timeCls}
            value={newBlock.date} onChange={(e) => setNewBlock((b) => ({ ...b, date: e.target.value }))} />
          <input type="time" data-testid="availability-block-start" className={timeCls} placeholder="start"
            value={newBlock.start_time} onChange={(e) => setNewBlock((b) => ({ ...b, start_time: e.target.value }))} />
          <input type="time" data-testid="availability-block-end" className={timeCls}
            value={newBlock.end_time} onChange={(e) => setNewBlock((b) => ({ ...b, end_time: e.target.value }))} />
          <input data-testid="availability-block-reason" className={`${inputCls} h-8 w-44 text-xs`} placeholder="Reason (optional)"
            value={newBlock.reason} onChange={(e) => setNewBlock((b) => ({ ...b, reason: e.target.value }))} />
          <button data-testid="availability-block-add" onClick={addBlock}
            className="flex h-8 items-center gap-1 rounded-md border border-white/10 px-2.5 text-xs text-zinc-300 transition-colors duration-150 hover:bg-white/5">
            <Plus size={12} /> Add block
          </button>
        </div>
      </div>
    </div>
  );
};
