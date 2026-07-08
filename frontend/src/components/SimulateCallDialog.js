import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Phone, PhoneCall, Shuffle, ArrowRight } from "@phosphor-icons/react";
import { toast } from "sonner";
import api, { formatApiError } from "../lib/api";
import {
  Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription,
} from "./ui/dialog";
import {
  Select, SelectContent, SelectItem, SelectTrigger, SelectValue,
} from "./ui/select";
import { CategoryBadge, OutcomeBadge, PriorityBadge, SentimentBadge } from "./CallBadges";
import { fmtTzDateTime } from "./AppointmentBadges";

export const SCENARIO_PRESETS = [
  { id: "new_client_booking", label: "New client — tax return booking", text: "New client wants to book a tax return appointment" },
  { id: "bas_question", label: "Existing client — BAS question", text: "Existing client with a question about their upcoming BAS lodgement" },
  { id: "invoice_complaint", label: "Invoice complaint", text: "Existing client angry about an invoice, believes they were overcharged" },
  { id: "complex_tax", label: "Complex tax question", text: "Caller asks a complex tax question the AI cannot answer" },
  { id: "document_followup", label: "Document follow-up", text: "Client following up on documents requested for their tax return" },
  { id: "ato_debt", label: "Urgent — ATO debt letter", text: "Urgent: client received an ATO debt letter and is panicking, needs help immediately" },
  { id: "supplier_bill", label: "Supplier — unpaid bill", text: "Supplier calling about an unpaid bill owed by the practice" },
  { id: "spam", label: "Spam / telemarketer", text: "Telemarketer trying to sell office supplies to the practice" },
  { id: "reschedule", label: "Reschedule appointment", text: "Client wants to reschedule an existing appointment to another day" },
  { id: "general_enquiry", label: "General enquiry", text: "Caller with a general enquiry about services offered and pricing" },
  { id: "pricing", label: "Pricing enquiry (answers from KB)", text: "Caller asks how much it costs to get an individual tax return done" },
  { id: "not_in_kb", label: "Niche question not in KB", text: "Caller asks a niche question about the audit treatment of crypto staking rewards inside an SMSF" },
];

const RANDOM_NAMES = ["Olivia Bakker", "Sam Whiteley", "Jess Naidoo", "Connor Blake", "Priyanka Rao", "Ethan Marsh"];

const inputCls =
  "h-9 w-full rounded-md border border-zinc-800 bg-zinc-900 px-3 text-sm text-zinc-200 focus:border-zinc-400 focus:outline-none";
const labelCls = "mb-1 block text-xs font-medium uppercase tracking-[0.12em] text-zinc-500";
const selectCls = "h-9 w-full border-zinc-800 bg-zinc-900 text-sm text-zinc-200 focus:ring-0 focus:border-zinc-400";

export const SimulateCallDialog = ({ open, onOpenChange, onCompleted }) => {
  const navigate = useNavigate();
  const [contacts, setContacts] = useState([]);
  const [mode, setMode] = useState("contact"); // contact | unknown
  const [contactId, setContactId] = useState("none");
  const [callerName, setCallerName] = useState("");
  const [callerPhone, setCallerPhone] = useState("");
  const [preset, setPreset] = useState(SCENARIO_PRESETS[0].id);
  const [freeText, setFreeText] = useState("");
  const [phase, setPhase] = useState("form"); // form | running | done
  const [result, setResult] = useState(null);

  useEffect(() => {
    if (open) {
      setPhase("form");
      setResult(null);
      api.get("/contacts", { params: { limit: 100 } }).then((r) => setContacts(r.data.items));
    }
  }, [open]);

  const randomise = () => {
    const p = SCENARIO_PRESETS[Math.floor(Math.random() * SCENARIO_PRESETS.length)];
    setPreset(p.id);
    setFreeText("");
    const useSeeded = Math.random() < 0.5;
    const eligible = contacts.filter((c) => (c.mobile || c.phone) && (c.first_name || c.last_name));
    if (useSeeded && eligible.length > 0) {
      setMode("contact");
      setContactId(eligible[Math.floor(Math.random() * eligible.length)].id);
    } else {
      setMode("unknown");
      setCallerName(RANDOM_NAMES[Math.floor(Math.random() * RANDOM_NAMES.length)]);
      setCallerPhone(`04${String(Math.floor(10000000 + Math.random() * 89999999))}`);
    }
    toast.info("Random scenario loaded");
  };

  const submit = async () => {
    const scenario = freeText.trim() || SCENARIO_PRESETS.find((p) => p.id === preset)?.text;
    if (!scenario) return toast.error("Pick a scenario or describe one");
    let name = callerName.trim() || null;
    let phone = callerPhone.trim() || null;
    if (mode === "contact") {
      const c = contacts.find((x) => x.id === contactId);
      if (!c) return toast.error("Pick a contact");
      name = `${c.first_name || ""} ${c.last_name || ""}`.trim() || c.business_name;
      phone = c.mobile || c.phone || null;
    }
    setPhase("running");
    try {
      const { data } = await api.post("/simulate/call", {
        scenario, caller_name: name, caller_phone: phone, direction: "inbound",
      });
      setResult(data);
      setPhase("done");
      onCompleted?.(data);
    } catch (err) {
      toast.error(formatApiError(err.response?.data?.detail) || "Simulation failed");
      setPhase("form");
    }
  };

  return (
    <Dialog open={open} onOpenChange={(v) => phase !== "running" && onOpenChange(v)}>
      <DialogContent className="max-w-xl border-white/10 bg-[#141416] text-zinc-200">
        <DialogHeader>
          <DialogTitle className="font-heading text-lg font-medium tracking-tight">Simulate incoming call</DialogTitle>
          <DialogDescription className="text-xs text-zinc-500">
            Runs the live LLM pipeline: contact matching, transcript, triage and task creation.
          </DialogDescription>
        </DialogHeader>

        {phase === "form" && (
          <div className="space-y-4" data-testid="simulate-form">
            <div className="flex gap-2">
              {[["contact", "Seeded contact"], ["unknown", "Unknown caller"]].map(([m, l]) => (
                <button
                  key={m}
                  data-testid={`simulate-mode-${m}`}
                  onClick={() => setMode(m)}
                  className={`h-8 rounded-md border px-3 text-xs transition-colors duration-150 ${
                    mode === m ? "border-white bg-white/10 text-white" : "border-white/10 text-zinc-400 hover:bg-white/5"
                  }`}
                >
                  {l}
                </button>
              ))}
              <button
                data-testid="simulate-random-button"
                onClick={randomise}
                className="ml-auto flex h-8 items-center gap-1.5 rounded-md border border-emerald-400/30 px-3 text-xs text-emerald-400 transition-colors duration-150 hover:bg-emerald-400/10"
              >
                <Shuffle size={13} /> Random scenario
              </button>
            </div>

            {mode === "contact" ? (
              <div>
                <label className={labelCls}>Contact</label>
                <Select value={contactId} onValueChange={setContactId}>
                  <SelectTrigger data-testid="simulate-contact-select" className={selectCls}><SelectValue placeholder="Pick a contact" /></SelectTrigger>
                  <SelectContent className="max-h-60 border-white/10 bg-[#1C1C1F] text-zinc-200">
                    <SelectItem value="none">Pick a contact…</SelectItem>
                    {contacts.filter((c) => c.mobile || c.phone).map((c) => (
                      <SelectItem key={c.id} value={c.id}>
                        {`${c.first_name || ""} ${c.last_name || ""}`.trim() || c.business_name} · {c.mobile || c.phone}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
            ) : (
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className={labelCls}>Caller name</label>
                  <input data-testid="simulate-caller-name-input" className={inputCls} value={callerName} onChange={(e) => setCallerName(e.target.value)} placeholder="e.g. Olivia Bakker" />
                </div>
                <div>
                  <label className={labelCls}>Caller phone</label>
                  <input data-testid="simulate-caller-phone-input" className={inputCls} value={callerPhone} onChange={(e) => setCallerPhone(e.target.value)} placeholder="04xx xxx xxx" />
                </div>
              </div>
            )}

            <div>
              <label className={labelCls}>Scenario preset</label>
              <Select value={preset} onValueChange={setPreset}>
                <SelectTrigger data-testid="simulate-scenario-select" className={selectCls}><SelectValue /></SelectTrigger>
                <SelectContent className="max-h-60 border-white/10 bg-[#1C1C1F] text-zinc-200">
                  {SCENARIO_PRESETS.map((p) => (
                    <SelectItem key={p.id} value={p.id}>{p.label}</SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <div>
              <label className={labelCls}>Or describe the call (overrides preset)</label>
              <textarea
                data-testid="simulate-freetext-input"
                rows={2}
                className="w-full rounded-md border border-zinc-800 bg-zinc-900 px-3 py-2 text-sm text-zinc-200 focus:border-zinc-400 focus:outline-none"
                value={freeText}
                onChange={(e) => setFreeText(e.target.value)}
                placeholder="Free-text scenario…"
              />
            </div>
            <div className="flex items-center justify-between">
              <span className="font-mono-data text-[10px] uppercase tracking-[0.15em] text-zinc-600">Direction: inbound</span>
              <button
                data-testid="simulate-submit-button"
                onClick={submit}
                className="flex h-9 items-center gap-2 rounded-md bg-zinc-50 px-4 text-sm font-medium text-zinc-950 transition-colors duration-150 hover:bg-white"
              >
                <PhoneCall size={15} /> Start call
              </button>
            </div>
          </div>
        )}

        {phase === "running" && (
          <div className="flex flex-col items-center gap-5 py-10" data-testid="simulate-running">
            <div className="relative">
              <span className="absolute inset-0 animate-ping rounded-full bg-emerald-400/20" />
              <div className="relative flex h-16 w-16 items-center justify-center rounded-full border border-emerald-400/40 bg-emerald-400/10">
                <Phone size={26} className="text-emerald-400" />
              </div>
            </div>
            <div className="flex items-end gap-1" aria-hidden="true">
              {[0, 1, 2, 3, 4, 5, 6].map((i) => (
                <span
                  key={i}
                  className="w-1 rounded-full bg-emerald-400/70"
                  style={{ height: `${8 + (i % 3) * 8}px`, animation: `pulse 0.9s ease-in-out ${i * 0.12}s infinite` }}
                />
              ))}
            </div>
            <p className="font-mono-data text-[11px] uppercase tracking-[0.2em] text-zinc-500">// call in progress</p>
            <p className="text-sm text-zinc-400">The AI receptionist is taking the call — usually 20–60 seconds.</p>
          </div>
        )}

        {phase === "done" && result && (
          <div className="space-y-4" data-testid="simulate-result">
            <div className="rounded-md border border-emerald-400/30 bg-emerald-400/5 px-4 py-3">
              <p className="font-mono-data text-[10px] uppercase tracking-[0.15em] text-emerald-400">Call completed</p>
              <p className="mt-2 text-sm leading-relaxed text-zinc-300" data-testid="simulate-result-summary">{result.call.summary}</p>
            </div>
            <div className="flex flex-wrap gap-2">
              <CategoryBadge value={result.call.category} />
              <OutcomeBadge value={result.call.outcome} />
              <SentimentBadge value={result.call.sentiment} />
              <PriorityBadge value={result.call.priority} />
            </div>
            <p className="text-sm text-zinc-400">
              {result.tasks.length} task{result.tasks.length === 1 ? "" : "s"} auto-created and assigned.
              {result.call.contact_id ? " Caller matched to an existing contact." : " No contact match — link on the call page."}
            </p>
            {result.appointment && (
              <div className="rounded-md border border-white/10 bg-[#101012] px-4 py-3" data-testid="simulate-result-appointment">
                <p className="font-mono-data text-[10px] uppercase tracking-[0.15em] text-emerald-400">Appointment booked in calendar</p>
                <p className="mt-1 text-sm text-zinc-300">{fmtTzDateTime(result.appointment.start)}</p>
                <button
                  data-testid="simulate-view-appointment-button"
                  onClick={() => { onOpenChange(false); navigate(`/appointments?appointment=${result.appointment.id}`); }}
                  className="mt-1.5 text-xs text-emerald-400 transition-colors duration-150 hover:text-emerald-300"
                >
                  View in calendar →
                </button>
              </div>
            )}
            <div className="flex justify-end gap-2">
              <button
                onClick={() => setPhase("form")}
                className="h-9 rounded-md border border-white/10 px-4 text-sm text-zinc-300 transition-colors duration-150 hover:bg-white/5"
              >
                Run another
              </button>
              <button
                data-testid="simulate-view-call-button"
                onClick={() => { onOpenChange(false); navigate(`/calls/${result.call.id}`); }}
                className="flex h-9 items-center gap-2 rounded-md bg-zinc-50 px-4 text-sm font-medium text-zinc-950 transition-colors duration-150 hover:bg-white"
              >
                View call <ArrowRight size={14} />
              </button>
            </div>
          </div>
        )}
      </DialogContent>
    </Dialog>
  );
};
