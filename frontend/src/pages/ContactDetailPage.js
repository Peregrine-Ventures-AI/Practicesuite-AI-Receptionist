import { useCallback, useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { ArrowLeft, PencilSimple, Trash, PhoneCall } from "@phosphor-icons/react";
import { toast } from "sonner";
import api, { formatApiError } from "../lib/api";
import { useAuth, MANAGER_ROLES } from "../context/AuthContext";
import { ContactFormDialog } from "../components/ContactFormDialog";
import { TypeBadge, StatusBadge, contactDisplayName } from "./ContactsPage";
import { ApptStatusBadge, SourceBadge, CancellationBadge, fmtTzDateTime, LOCATION_LABELS } from "../components/AppointmentBadges";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "../components/ui/tabs";
import {
  AlertDialog, AlertDialogAction, AlertDialogCancel, AlertDialogContent,
  AlertDialogDescription, AlertDialogFooter, AlertDialogHeader, AlertDialogTitle,
} from "../components/ui/alert-dialog";

function ProfileRow({ label, value, testId }) {
  return (
    <div className="border-b border-white/5 py-2.5">
      <p className="text-[10px] font-medium uppercase tracking-[0.15em] text-zinc-600">{label}</p>
      <p className="mt-0.5 text-sm text-zinc-300" data-testid={testId}>{value || "—"}</p>
    </div>
  );
}

function EmptyState({ text, testId }) {
  return (
    <div className="rounded-md border border-dashed border-white/10 px-6 py-12 text-center" data-testid={testId}>
      <p className="font-mono-data text-[11px] uppercase tracking-[0.15em] text-zinc-600">{text}</p>
    </div>
  );
}

const tabTrigger =
  "rounded-none border-b-2 border-transparent bg-transparent px-1 pb-2 text-sm text-zinc-500 shadow-none transition-colors duration-150 hover:text-zinc-300 data-[state=active]:border-white data-[state=active]:bg-transparent data-[state=active]:text-white data-[state=active]:shadow-none";

export default function ContactDetailPage() {
  const { id } = useParams();
  const navigate = useNavigate();
  const { user } = useAuth();
  const canManage = MANAGER_ROLES.includes(user.role);

  const [contact, setContact] = useState(null);
  const [spouse, setSpouse] = useState(null);
  const [accountant, setAccountant] = useState(null);
  const [calls, setCalls] = useState([]);
  const [appointments, setAppointments] = useState([]);
  const [notFound, setNotFound] = useState(false);
  const [editOpen, setEditOpen] = useState(false);
  const [deleteOpen, setDeleteOpen] = useState(false);

  const load = useCallback(async () => {
    try {
      const { data } = await api.get(`/contacts/${id}`);
      setContact(data);
      setSpouse(null);
      setAccountant(null);
      if (data.spouse_partner_id) {
        api.get(`/contacts/${data.spouse_partner_id}`).then((r) => setSpouse(r.data)).catch(() => {});
      }
      if (data.assigned_accountant_id) {
        api.get("/users").then((r) =>
          setAccountant(r.data.find((u) => u.id === data.assigned_accountant_id) || null)
        ).catch(() => {});
      }
      api.get("/calls", { params: { contact_id: id, limit: 20 } }).then((r) => setCalls(r.data.items)).catch(() => setCalls([]));
      api.get("/appointments", { params: { contact_id: id, limit: 50 } }).then((r) => setAppointments(r.data.items)).catch(() => setAppointments([]));
    } catch (e) {
      setNotFound(true);
    }
  }, [id]);

  useEffect(() => { load(); }, [load]);

  const doDelete = async () => {
    try {
      await api.delete(`/contacts/${id}`);
      toast.success("Contact deleted");
      navigate("/contacts");
    } catch (err) {
      toast.error(formatApiError(err.response?.data?.detail) || "Failed to delete");
    }
  };

  if (notFound) {
    return (
      <div className="px-8 py-8">
        <p className="text-sm text-zinc-500">Contact not found.</p>
      </div>
    );
  }
  if (!contact) {
    return <div className="px-8 py-8 text-sm text-zinc-500">Loading…</div>;
  }

  return (
    <div className="px-8 py-8" data-testid="contact-detail-page">
      <button
        data-testid="contact-back-button"
        onClick={() => navigate("/contacts")}
        className="flex items-center gap-1.5 text-xs text-zinc-500 transition-colors duration-150 hover:text-zinc-300"
      >
        <ArrowLeft size={13} /> Back to contacts
      </button>

      <div className="mt-4 flex items-start justify-between">
        <div>
          <h1 className="font-heading text-3xl font-medium tracking-tight" data-testid="contact-detail-name">
            {contactDisplayName(contact)}
          </h1>
          <div className="mt-2 flex items-center gap-2">
            <TypeBadge value={contact.contact_type} />
            <StatusBadge value={contact.client_status} />
            <span className="font-mono-data text-[10px] uppercase tracking-[0.1em] text-zinc-500">
              {contact.entity_type.replace("_", " ")}
            </span>
            <CancellationBadge count={contact.cancellation_count} testId="contact-cancellation-badge" />
          </div>
        </div>
        {canManage && (
          <div className="flex gap-2">
            <button
              data-testid="contact-edit-button"
              onClick={() => setEditOpen(true)}
              className="flex h-9 items-center gap-2 rounded-md border border-white/10 px-4 text-sm text-zinc-200 transition-colors duration-150 hover:bg-white/5"
            >
              <PencilSimple size={14} /> Edit
            </button>
            <button
              data-testid="contact-delete-button"
              onClick={() => setDeleteOpen(true)}
              className="flex h-9 items-center gap-2 rounded-md border border-red-500/30 px-4 text-sm text-red-400 transition-colors duration-150 hover:bg-red-500/10"
            >
              <Trash size={14} /> Delete
            </button>
          </div>
        )}
      </div>

      <div className="mt-8 grid gap-6 lg:grid-cols-3">
        {/* Profile panel */}
        <div className="lg:sticky lg:top-24 lg:self-start">
          <div className="rounded-md border border-white/10 bg-[#141416] p-5" data-testid="contact-profile-panel">
            <p className="font-mono-data text-[10px] uppercase tracking-[0.2em] text-zinc-600">Profile</p>
            <ProfileRow label="Business" value={contact.business_name} />
            <ProfileRow label="ABN" value={contact.abn} testId="contact-detail-abn" />
            <ProfileRow label="ACN" value={contact.acn} />
            <ProfileRow label="Phone" value={contact.phone} />
            <ProfileRow label="Mobile" value={contact.mobile} testId="contact-detail-mobile" />
            <ProfileRow label="Email" value={contact.email} testId="contact-detail-email" />
            <ProfileRow label="Preferred method" value={contact.preferred_contact_method} />
            <ProfileRow
              label="Spouse / partner"
              testId="contact-detail-spouse"
              value={
                spouse ? (
                  <button
                    onClick={() => navigate(`/contacts/${spouse.id}`)}
                    className="text-emerald-400 transition-colors duration-150 hover:text-emerald-300"
                  >
                    {contactDisplayName(spouse)}
                  </button>
                ) : contact.spouse_partner_id ? "…" : null
              }
            />
            <ProfileRow label="Assigned accountant" value={accountant?.name} testId="contact-detail-accountant" />
          </div>
        </div>

        {/* Tabs */}
        <div className="lg:col-span-2">
          <Tabs defaultValue="calls">
            <TabsList className="h-auto w-full justify-start gap-6 rounded-none border-b border-white/10 bg-transparent p-0">
              <TabsTrigger data-testid="tab-recent-calls" value="calls" className={tabTrigger}>
                Recent Calls {calls.length > 0 && <span className="ml-1.5 font-mono-data text-[10px] text-zinc-500">{calls.length}</span>}
              </TabsTrigger>
              <TabsTrigger data-testid="tab-appointments" value="appointments" className={tabTrigger}>
                Appointments {appointments.length > 0 && <span className="ml-1.5 font-mono-data text-[10px] text-zinc-500">{appointments.length}</span>}
              </TabsTrigger>
              <TabsTrigger data-testid="tab-tasks" value="tasks" className={tabTrigger}>Open Tasks</TabsTrigger>
              <TabsTrigger data-testid="tab-notes" value="notes" className={tabTrigger}>Notes</TabsTrigger>
            </TabsList>

            <TabsContent value="calls" className="mt-5 space-y-3">
              {calls.length === 0 ? (
                <EmptyState text="// no calls recorded for this contact" testId="calls-empty-state" />
              ) : (
                calls.map((call) => (
                  <div key={call.id} className="rounded-md border border-white/10 bg-[#141416] p-4" data-testid={`contact-call-${call.id}`}>
                    <div className="flex items-center justify-between">
                      <div className="flex items-center gap-2">
                        <PhoneCall size={14} className="text-emerald-400" />
                        <span className="font-mono-data text-[10px] uppercase tracking-[0.1em] text-zinc-400">
                          {call.category.replace(/_/g, " ")}
                        </span>
                        <TypeBadge value={call.outcome.replace(/_/g, " ")} />
                      </div>
                      <span className="text-xs text-zinc-600">
                        {new Date(call.created_at).toLocaleString("en-AU", { dateStyle: "medium", timeStyle: "short" })}
                      </span>
                    </div>
                    <p className="mt-2 text-sm leading-relaxed text-zinc-400">{call.summary}</p>
                  </div>
                ))
              )}
            </TabsContent>

            <TabsContent value="appointments" className="mt-5 space-y-3">
              {appointments.length === 0 ? (
                <EmptyState text="// no appointments for this contact" testId="appointments-empty-state" />
              ) : (
                appointments.map((a) => (
                  <div key={a.id} className="rounded-md border border-white/10 bg-[#141416] p-4" data-testid={`contact-appt-${a.id}`}>
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-2">
                        <span className="h-2.5 w-2.5 shrink-0 rounded-full" style={{ backgroundColor: a.type_color || "#10B981" }} />
                        <span className="text-sm text-zinc-200">{a.type_name}</span>
                        <ApptStatusBadge value={a.status} />
                        <SourceBadge createdBy={a.created_by} />
                      </div>
                      <span className="font-mono-data text-[10px] text-zinc-500">{fmtTzDateTime(a.start)}</span>
                    </div>
                    <p className="mt-1.5 text-xs text-zinc-500">
                      with {a.staff_name || "—"} · {LOCATION_LABELS[a.location] || a.location}
                    </p>
                  </div>
                ))
              )}
            </TabsContent>

            <TabsContent value="tasks" className="mt-5">
              <EmptyState text="// tasks arrive in a later phase" testId="tasks-empty-state" />
            </TabsContent>

            <TabsContent value="notes" className="mt-5">
              {contact.notes ? (
                <div className="rounded-md border border-white/10 bg-[#141416] p-4" data-testid="contact-notes-content">
                  <p className="text-sm leading-relaxed text-zinc-300">{contact.notes}</p>
                </div>
              ) : (
                <EmptyState text="// no notes on this contact" testId="notes-empty-state" />
              )}
            </TabsContent>
          </Tabs>
        </div>
      </div>

      <ContactFormDialog open={editOpen} onOpenChange={setEditOpen} contact={contact} onSaved={load} />

      <AlertDialog open={deleteOpen} onOpenChange={setDeleteOpen}>
        <AlertDialogContent className="border-white/10 bg-[#141416] text-zinc-200">
          <AlertDialogHeader>
            <AlertDialogTitle className="font-heading">Delete this contact?</AlertDialogTitle>
            <AlertDialogDescription className="text-zinc-500">
              {contactDisplayName(contact)} will be permanently removed. This cannot be undone.
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel className="border-white/10 bg-transparent text-zinc-300 hover:bg-white/5 hover:text-white">Cancel</AlertDialogCancel>
            <AlertDialogAction
              data-testid="contact-delete-confirm-button"
              onClick={doDelete}
              className="bg-red-500 text-white hover:bg-red-600"
            >
              Delete
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </div>
  );
}
