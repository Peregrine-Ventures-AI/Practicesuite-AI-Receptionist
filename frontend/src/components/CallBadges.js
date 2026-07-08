export const badgeBase =
  "inline-block rounded-sm border px-2 py-0.5 font-mono-data text-[10px] uppercase tracking-[0.1em]";

const TONE = {
  emerald: "text-emerald-400 border-emerald-400/30 bg-emerald-400/5",
  amber: "text-amber-400 border-amber-400/30 bg-amber-400/5",
  red: "text-red-400 border-red-400/30 bg-red-400/5",
  zinc: "text-zinc-300 border-white/20 bg-white/5",
  dim: "text-zinc-500 border-white/10 bg-transparent",
};

const OUTCOME_TONE = {
  resolved: "emerald", appointment_booked: "emerald", message_taken: "zinc",
  escalated: "red", callback_requested: "amber", no_action: "dim",
  answered: "emerald", no_answer: "dim", voicemail_left: "zinc",
  promised_payment: "emerald", disputed_invoice: "red", wrong_number: "dim",
  follow_up_required: "amber", documents_promised: "emerald",
};
const SENTIMENT_TONE = { positive: "emerald", neutral: "zinc", negative: "amber", frustrated: "red" };
const PRIORITY_TONE = { urgent: "red", high: "amber", normal: "zinc", low: "dim" };
const MATCH_TONE = { client: "emerald", lead: "amber", supplier: "zinc", unknown: "dim" };
const STATUS_TONE = {
  new: "zinc", assigned: "amber", in_progress: "emerald", waiting_on_client: "amber",
  waiting_on_staff: "amber", completed: "emerald", closed: "dim", cancelled: "dim",
};

const label = (v) => (v || "").replace(/_/g, " ");

export const Chip = ({ tone = "zinc", children, testId }) => (
  <span data-testid={testId} className={`${badgeBase} ${TONE[tone]}`}>{children}</span>
);

export const CategoryBadge = ({ value }) => <Chip tone="zinc">{label(value)}</Chip>;
export const OutcomeBadge = ({ value }) => <Chip tone={OUTCOME_TONE[value] || "zinc"}>{label(value)}</Chip>;
export const SentimentBadge = ({ value }) => <Chip tone={SENTIMENT_TONE[value] || "zinc"}>{label(value)}</Chip>;
export const PriorityBadge = ({ value }) => <Chip tone={PRIORITY_TONE[value] || "zinc"}>{label(value)}</Chip>;
export const StatusBadge = ({ value }) => <Chip tone={STATUS_TONE[value] || "zinc"}>{label(value)}</Chip>;
export const MatchBadge = ({ contactType }) => (
  <Chip tone={MATCH_TONE[contactType] || "dim"}>
    {contactType === "client" ? "existing client" : contactType || "unknown"}
  </Chip>
);

export const PRIORITY_RANK = { urgent: 0, high: 1, normal: 2, low: 3 };

export const fmtDateTime = (iso) =>
  new Date(iso).toLocaleString("en-AU", { dateStyle: "medium", timeStyle: "short" });

export const fmtDuration = (secs) => {
  if (!secs && secs !== 0) return "—";
  const m = Math.floor(secs / 60);
  const s = secs % 60;
  return `${m}:${String(s).padStart(2, "0")}`;
};
