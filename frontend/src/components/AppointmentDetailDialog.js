import { useCallback, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { PhoneCall, ArrowSquareOut } from "@phosphor-icons/react";
import { toast } from "sonner";
import api, { formatApiError } from "../lib/api";
import {
  Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription,
} from "./ui/dialog";
import {
  AlertDialog, AlertDialogAction, AlertDialogCancel, AlertDialogContent,
  AlertDialogDescription, AlertDialogFooter, AlertDialogHeader, AlertDialogTitle,
} from "./ui/alert-dialog";
import { SlotPicker } from "./BookAppointmentDialog";
import {
  ApptStatusBadge, SourceBadge, CancellationBadge, fmtTzDateTime, fmtTzTime,
  LOCATION_LABELS, DEFAULT_TZ,
} from "./AppointmentBadges";

function Row({ label, children, testId }) {
  return (
    <div className="border-b border-white/5 py-2">
      <p className="text-[10px] font-medium uppercase tracking-[0.15em] text-zinc-600">{label}</p>
      <div className="mt-0.5 text-sm text-zinc-300" data-testid={testId}>{children || "—"}</div>
    </div>
  );
}

const TONE_BTN = {
  default: "border-white/10 text-zinc-300 hover:bg-white/5",
  emerald: "border-emerald-400/30 text-emerald-400 hover:bg-emerald-400/10",
  amber: "border-amber-400/30 text-amber-400 hover:bg-amber-400/10",
  red: "border-red-400/30 text-red-400 hover:bg-red-400/10",
};

const ActionBtn = ({ testId, tone = "default", onClick, children }) => (
  <button data-testid={testId} onClick={onClick}
    className={`h-8 rounded-md border px-3 text-xs transition-colors duration-150 ${TONE_BTN[tone]}`}>
    {children}
  </button>
);

export function AppointmentDetailDialog({ appointmentId, open, onOpenChange, onChanged, tz = DEFAULT_TZ }) {
  const navigate = useNavigate();
  const [appt, setAppt] = useState(null);
  const [contact, setContact] = useState(null);
  const [original, setOriginal] = useState(null);
  const [resMode, setResMode] = useState(false);
  const [resDate, setResDate] = useState(new Date());
  const [resSlot, setResSlot] = useState(null);
  const [cancelOpen, setCancelOpen] = useState(false);

  const load = useCallback(async () => {
    if (!appointmentId) return;
    setResMode(false);
    setResSlot(null);
    setResDate(new Date());
    try {
      const { data } = await api.get(`/appointments/${appointmentId}`);
      setAppt(data);
      if (data.contact_id) {
        api.get(`/contacts/${data.contact_id}`).then((r) => setContact(r.data)).catch(() => setContact(null));
      } else setContact(null);
      if (data.rescheduled_from) {
        api.get(`/appointments/${data.rescheduled_from}`).then((r) => setOriginal(r.data)).catch(() => setOriginal(null));
      } else setOriginal(null);
    } catch {
      setAppt(null);
    }
  }, [appointmentId]);

  useEffect(() => { if (open) load(); }, [open, load]);

  const setStatus = async (status, msg) => {
    try {
      await api.patch(`/appointments/${appt.id}`, { status });
      toast.success(msg);
      onChanged?.();
      load();
    } catch (err) {
      toast.error(formatApiError(err.response?.data?.detail) || "Update failed");
    }
  };

  const doCancel = async () => {
    try {
      await api.post(`/appointments/${appt.id}/cancel`);
      toast.success("Appointment cancelled");
      onChanged?.();
      load();
    } catch (err) {
      toast.error(formatApiError(err.response?.data?.detail) || "Cancel failed");
    }
  };

  const doReschedule = async () => {
    if (!resSlot) return;
    try {
      await api.post(`/appointments/${appt.id}/reschedule`, { start: resSlot.start, staff_id: resSlot.staff_id });
      toast.success("Appointment rescheduled — new booking created");
      onChanged?.();
      onOpenChange(false);
    } catch (err) {
      toast.error(formatApiError(err.response?.data?.detail) || "Reschedule failed");
    }
  };

  const goTo = (path) => { onOpenChange(false); navigate(path); };
  const active = appt && ["scheduled", "confirmed"].includes(appt.status);

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-h-[90vh] max-w-lg overflow-y-auto border-white/10 bg-[#141416] text-zinc-200" data-testid="appointment-detail-dialog">
        {!appt ? (
          <p className="py-8 text-center text-sm text-zinc-500">Loading appointment…</p>
        ) : (
          <>
            <DialogHeader>
              <DialogTitle className="flex items-center gap-2 font-heading text-lg font-medium tracking-tight">
                <span className="h-3 w-3 rounded-full" style={{ backgroundColor: appt.type_color || "#10B981" }} />
                {appt.type_name || "Appointment"}
              </DialogTitle>
              <DialogDescription asChild>
                <div className="flex flex-wrap items-center gap-2 pt-1">
                  <ApptStatusBadge value={appt.status} testId="appt-detail-status" />
                  <SourceBadge createdBy={appt.created_by} testId="appt-detail-source-badge" />
                  {contact && <CancellationBadge count={contact.cancellation_count} testId="appt-detail-cancellation-badge" />}
                </div>
              </DialogDescription>
            </DialogHeader>

            <div>
              <Row label="When" testId="appt-detail-when">
                {fmtTzDateTime(appt.start, tz)} – {fmtTzTime(appt.end, tz)} <span className="text-zinc-600">({tz})</span>
              </Row>
              <Row label="Contact" testId="appt-detail-contact">
                {appt.contact_id ? (
                  <button onClick={() => goTo(`/contacts/${appt.contact_id}`)} className="text-emerald-400 transition-colors duration-150 hover:text-emerald-300">
                    {appt.contact_name || "View contact"}
                  </button>
                ) : null}
              </Row>
              <Row label="Staff" testId="appt-detail-staff">{appt.staff_name}</Row>
              <Row label="Location" testId="appt-detail-location">
                {LOCATION_LABELS[appt.location] || appt.location}
                {appt.meeting_link && (
                  <a href={appt.meeting_link} target="_blank" rel="noreferrer" className="ml-2 inline-flex items-center gap-1 text-xs text-emerald-400 hover:text-emerald-300">
                    Join link <ArrowSquareOut size={11} />
                  </a>
                )}
              </Row>
              {appt.notes && <Row label="Notes" testId="appt-detail-notes">{appt.notes}</Row>}
              <Row label="Booked by" testId="appt-detail-created-by">{appt.created_by_name || (appt.created_by === "ai" ? "AI Receptionist" : "—")}</Row>
              {appt.source_call_id && (
                <Row label="Source call" testId="appt-view-call-link">
                  <button onClick={() => goTo(`/calls/${appt.source_call_id}`)} className="inline-flex items-center gap-1.5 text-emerald-400 transition-colors duration-150 hover:text-emerald-300">
                    <PhoneCall size={13} /> View the call that booked this
                  </button>
                </Row>
              )}
              {original && (
                <Row label="Rescheduled from" testId="appt-rescheduled-from">
                  Originally {fmtTzDateTime(original.start, tz)}
                </Row>
              )}
            </div>

            {active && !resMode && (
              <div className="flex flex-wrap gap-2 pt-1">
                {appt.status === "scheduled" && (
                  <ActionBtn testId="appt-confirm-button" tone="emerald" onClick={() => setStatus("confirmed", "Appointment confirmed")}>Confirm</ActionBtn>
                )}
                <ActionBtn testId="appt-complete-button" onClick={() => setStatus("completed", "Marked completed")}>Complete</ActionBtn>
                <ActionBtn testId="appt-noshow-button" tone="amber" onClick={() => setStatus("no_show", "Marked as no-show")}>No-show</ActionBtn>
                <ActionBtn testId="appt-reschedule-button" onClick={() => setResMode(true)}>Reschedule</ActionBtn>
                <ActionBtn testId="appt-cancel-button" tone="red" onClick={() => setCancelOpen(true)}>Cancel</ActionBtn>
              </div>
            )}

            {resMode && (
              <div className="space-y-3 rounded-md border border-white/10 bg-[#101012] p-3" data-testid="reschedule-panel">
                <p className="font-mono-data text-[10px] uppercase tracking-[0.15em] text-zinc-500">Pick a new time (links back to this booking)</p>
                <SlotPicker
                  typeId={appt.appointment_type_id}
                  excludeId={appt.id}
                  date={resDate}
                  onDateChange={setResDate}
                  slot={resSlot}
                  onSlotChange={setResSlot}
                  tz={tz}
                />
                <div className="flex justify-end gap-2">
                  <button onClick={() => setResMode(false)}
                    className="h-8 rounded-md border border-white/10 px-3 text-xs text-zinc-300 transition-colors duration-150 hover:bg-white/5">
                    Back
                  </button>
                  <button data-testid="appt-reschedule-confirm-button" disabled={!resSlot} onClick={doReschedule}
                    className="h-8 rounded-md bg-zinc-50 px-3 text-xs font-medium text-zinc-950 transition-colors duration-150 hover:bg-white disabled:opacity-40">
                    Confirm reschedule
                  </button>
                </div>
              </div>
            )}
          </>
        )}

        <AlertDialog open={cancelOpen} onOpenChange={setCancelOpen}>
          <AlertDialogContent className="border-white/10 bg-[#141416] text-zinc-200">
            <AlertDialogHeader>
              <AlertDialogTitle className="font-heading">Cancel this appointment?</AlertDialogTitle>
              <AlertDialogDescription className="text-zinc-500">
                The slot is freed up immediately. Repeated cancellations are tracked on the contact.
              </AlertDialogDescription>
            </AlertDialogHeader>
            <AlertDialogFooter>
              <AlertDialogCancel className="border-white/10 bg-transparent text-zinc-300 hover:bg-white/5 hover:text-white">Keep it</AlertDialogCancel>
              <AlertDialogAction data-testid="appt-cancel-confirm-button" onClick={doCancel} className="bg-red-500 text-white hover:bg-red-600">
                Cancel appointment
              </AlertDialogAction>
            </AlertDialogFooter>
          </AlertDialogContent>
        </AlertDialog>
      </DialogContent>
    </Dialog>
  );
}
