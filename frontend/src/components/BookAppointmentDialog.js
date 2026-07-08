import { useEffect, useState } from "react";
import { CalendarBlank, Warning, CheckCircle } from "@phosphor-icons/react";
import { toast } from "sonner";
import api, { formatApiError } from "../lib/api";
import {
  Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription,
} from "./ui/dialog";
import {
  Select, SelectContent, SelectItem, SelectTrigger, SelectValue,
} from "./ui/select";
import { Popover, PopoverContent, PopoverTrigger } from "./ui/popover";
import { Calendar } from "./ui/calendar";
import { fmtTzTime, ymd, LOCATION_LABELS, DEFAULT_TZ } from "./AppointmentBadges";

const inputCls =
  "h-9 w-full rounded-md border border-zinc-800 bg-zinc-900 px-3 text-sm text-zinc-200 focus:border-zinc-400 focus:outline-none";
const labelCls = "mb-1 block text-xs font-medium uppercase tracking-[0.12em] text-zinc-500";
const selectCls = "h-9 w-full border-zinc-800 bg-zinc-900 text-sm text-zinc-200 focus:ring-0 focus:border-zinc-400";

export const contactLabel = (c) =>
  `${c.first_name || ""} ${c.last_name || ""}`.trim() || c.business_name || "Unnamed";

/** Date + real-availability slot picker (reused by booking and reschedule). */
export function SlotPicker({ typeId, staffId = "any", excludeId, date, onDateChange, slot, onSlotChange, tz = DEFAULT_TZ }) {
  const [slots, setSlots] = useState(null);
  const [calOpen, setCalOpen] = useState(false);

  useEffect(() => {
    if (!typeId || !date) { setSlots([]); return; }
    setSlots(null);
    const params = { appointment_type_id: typeId, date: ymd(date) };
    if (staffId && staffId !== "any") params.staff_id = staffId;
    if (excludeId) params.exclude_appointment_id = excludeId;
    api.get("/appointments/slots", { params })
      .then((r) => setSlots(r.data.slots))
      .catch(() => setSlots([]));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [typeId, staffId, excludeId, date]);

  return (
    <div className="space-y-3">
      <div>
        <label className={labelCls}>Date</label>
        <Popover open={calOpen} onOpenChange={setCalOpen}>
          <PopoverTrigger asChild>
            <button type="button" data-testid="slot-date-button" className={`${inputCls} flex items-center gap-2 text-left`}>
              <CalendarBlank size={14} className="shrink-0 text-zinc-500" />
              {date ? date.toLocaleDateString("en-AU", { weekday: "long", day: "numeric", month: "long", year: "numeric" }) : "Pick a date"}
            </button>
          </PopoverTrigger>
          <PopoverContent align="start" className="w-auto border-white/10 bg-[#1C1C1F] p-0">
            <Calendar
              mode="single"
              selected={date}
              disabled={{ before: new Date() }}
              onSelect={(d) => { if (d) { onDateChange(d); onSlotChange(null); setCalOpen(false); } }}
              className="bg-[#1C1C1F] text-zinc-200"
            />
          </PopoverContent>
        </Popover>
      </div>
      <div>
        <label className={labelCls}>
          Available slots {Array.isArray(slots) && slots.length > 0 && (
            <span className="normal-case tracking-normal text-zinc-600">({slots.length})</span>
          )}
        </label>
        {slots === null ? (
          <p className="rounded-md border border-dashed border-white/10 px-3 py-4 text-center font-mono-data text-[10px] uppercase tracking-[0.15em] text-zinc-600">// finding slots…</p>
        ) : slots.length === 0 ? (
          <p data-testid="slots-empty" className="rounded-md border border-dashed border-white/10 px-3 py-4 text-center font-mono-data text-[10px] uppercase tracking-[0.15em] text-zinc-600">
            // no slots this day — try another date
          </p>
        ) : (
          <div className="grid max-h-48 grid-cols-2 gap-2 overflow-y-auto pr-1 sm:grid-cols-3" data-testid="slots-grid">
            {slots.map((s, i) => {
              const selected = slot && slot.start === s.start && slot.staff_id === s.staff_id;
              return (
                <button
                  key={`${s.start}-${s.staff_id}`}
                  type="button"
                  data-testid={`slot-option-${i}`}
                  onClick={() => onSlotChange(s)}
                  className={`rounded-md border px-2 py-1.5 text-left transition-colors duration-150 ${
                    selected ? "border-emerald-400 bg-emerald-400/10" : "border-white/10 hover:bg-white/5"
                  }`}
                >
                  <p className={`font-mono-data text-xs ${selected ? "text-emerald-400" : "text-zinc-200"}`}>{fmtTzTime(s.start, tz)}</p>
                  <p className="truncate text-[10px] text-zinc-500">{s.staff_name}</p>
                </button>
              );
            })}
          </div>
        )}
      </div>
    </div>
  );
}

export function BookAppointmentDialog({ open, onOpenChange, onSaved, tz = DEFAULT_TZ, presetContactId }) {
  const [contacts, setContacts] = useState([]);
  const [types, setTypes] = useState([]);
  const [staff, setStaff] = useState([]);
  const [contactId, setContactId] = useState("none");
  const [contactDetail, setContactDetail] = useState(null);
  const [typeId, setTypeId] = useState("");
  const [staffId, setStaffId] = useState("any");
  const [date, setDate] = useState(new Date());
  const [slot, setSlot] = useState(null);
  const [location, setLocation] = useState("");
  const [notes, setNotes] = useState("");
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (!open) return;
    setContactId(presetContactId || "none");
    setTypeId("");
    setStaffId("any");
    setDate(new Date());
    setSlot(null);
    setNotes("");
    setSaving(false);
    api.get("/contacts", { params: { limit: 100 } }).then((r) => setContacts(r.data.items)).catch(() => {});
    api.get("/appointment-types", { params: { active_only: true } }).then((r) => {
      setTypes(r.data);
      if (r.data.length > 0) setTypeId(r.data[0].id);
    }).catch(() => {});
    Promise.all([api.get("/users"), api.get("/availability")]).then(([u, a]) => {
      const availIds = new Set(a.data.map((x) => x.staff_id));
      setStaff(u.data.filter((x) => availIds.has(x.id)));
    }).catch(() => {});
  }, [open, presetContactId]);

  useEffect(() => {
    if (contactId && contactId !== "none") {
      api.get(`/contacts/${contactId}`).then((r) => setContactDetail(r.data)).catch(() => setContactDetail(null));
    } else setContactDetail(null);
  }, [contactId]);

  const selectedType = types.find((t) => t.id === typeId);
  useEffect(() => {
    if (selectedType) setLocation(selectedType.location_options?.[0] || "phone");
    setSlot(null);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [typeId]);

  const submit = async () => {
    if (contactId === "none") return toast.error("Pick a contact");
    if (!typeId) return toast.error("Pick an appointment type");
    if (!slot) return toast.error("Pick an available slot");
    setSaving(true);
    try {
      await api.post("/appointments", {
        contact_id: contactId,
        staff_id: slot.staff_id,
        appointment_type_id: typeId,
        start: slot.start,
        location,
        notes: notes.trim() || null,
      });
      toast.success("Appointment booked");
      onSaved?.();
      onOpenChange(false);
    } catch (err) {
      toast.error(formatApiError(err.response?.data?.detail) || "Booking failed");
    } finally {
      setSaving(false);
    }
  };

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-h-[90vh] max-w-lg overflow-y-auto border-white/10 bg-[#141416] text-zinc-200" data-testid="book-appointment-dialog">
        <DialogHeader>
          <DialogTitle className="font-heading text-lg font-medium tracking-tight">Book appointment</DialogTitle>
          <DialogDescription className="text-xs text-zinc-500">
            Slots come from the live availability engine ({tz}).
          </DialogDescription>
        </DialogHeader>

        <div className="space-y-4">
          <div>
            <label className={labelCls}>Contact</label>
            <Select value={contactId} onValueChange={setContactId}>
              <SelectTrigger data-testid="book-contact-select" className={selectCls}><SelectValue placeholder="Pick a contact" /></SelectTrigger>
              <SelectContent className="max-h-60 border-white/10 bg-[#1C1C1F] text-zinc-200">
                <SelectItem value="none">Pick a contact…</SelectItem>
                {contacts.map((c) => (
                  <SelectItem key={c.id} value={c.id}>{contactLabel(c)}{c.mobile || c.phone ? ` · ${c.mobile || c.phone}` : ""}</SelectItem>
                ))}
              </SelectContent>
            </Select>
            {contactDetail?.cancellation_count >= 2 && (
              <p data-testid="book-cancellation-warning" className="mt-2 flex items-center gap-1.5 rounded-md border border-red-400/30 bg-red-400/5 px-3 py-2 text-xs text-red-400">
                <Warning size={13} weight="fill" /> This contact has cancelled {contactDetail.cancellation_count} appointments before.
              </p>
            )}
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className={labelCls}>Appointment type</label>
              <Select value={typeId} onValueChange={setTypeId}>
                <SelectTrigger data-testid="book-type-select" className={selectCls}><SelectValue placeholder="Type…" /></SelectTrigger>
                <SelectContent className="max-h-60 border-white/10 bg-[#1C1C1F] text-zinc-200">
                  {types.map((t) => (
                    <SelectItem key={t.id} value={t.id}>{t.name} · {t.duration_minutes}m</SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <div>
              <label className={labelCls}>Staff member</label>
              <Select value={staffId} onValueChange={(v) => { setStaffId(v); setSlot(null); }}>
                <SelectTrigger data-testid="book-staff-select" className={selectCls}><SelectValue /></SelectTrigger>
                <SelectContent className="border-white/10 bg-[#1C1C1F] text-zinc-200">
                  <SelectItem value="any">Any available staff</SelectItem>
                  {staff.map((u) => <SelectItem key={u.id} value={u.id}>{u.name}</SelectItem>)}
                </SelectContent>
              </Select>
            </div>
          </div>

          <SlotPicker typeId={typeId} staffId={staffId} date={date} onDateChange={setDate} slot={slot} onSlotChange={setSlot} tz={tz} />

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className={labelCls}>Location</label>
              <Select value={location} onValueChange={setLocation}>
                <SelectTrigger data-testid="book-location-select" className={selectCls}><SelectValue /></SelectTrigger>
                <SelectContent className="border-white/10 bg-[#1C1C1F] text-zinc-200">
                  {(selectedType?.location_options || Object.keys(LOCATION_LABELS)).map((l) => (
                    <SelectItem key={l} value={l}>{LOCATION_LABELS[l] || l}</SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <div>
              <label className={labelCls}>Notes (optional)</label>
              <input data-testid="book-notes-input" className={inputCls} value={notes} onChange={(e) => setNotes(e.target.value)} placeholder="Anything to note…" />
            </div>
          </div>

          <div className="flex justify-end gap-2 pt-1">
            <button onClick={() => onOpenChange(false)}
              className="h-9 rounded-md border border-white/10 px-4 text-sm text-zinc-300 transition-colors duration-150 hover:bg-white/5">
              Cancel
            </button>
            <button data-testid="book-submit-button" onClick={submit} disabled={saving}
              className="flex h-9 items-center gap-2 rounded-md bg-emerald-500 px-4 text-sm font-medium text-zinc-950 transition-colors duration-150 hover:bg-emerald-400 disabled:opacity-50">
              <CheckCircle size={15} /> {saving ? "Booking…" : "Book appointment"}
            </button>
          </div>
        </div>
      </DialogContent>
    </Dialog>
  );
}
