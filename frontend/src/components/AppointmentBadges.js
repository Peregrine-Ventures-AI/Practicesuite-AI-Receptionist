import { Robot, User, Warning } from "@phosphor-icons/react";
import { Chip } from "./CallBadges";

export const DEFAULT_TZ = "Australia/Sydney";

const APPT_TONE = {
  scheduled: "zinc", confirmed: "emerald", completed: "emerald",
  cancelled: "dim", rescheduled: "amber", no_show: "red",
};

export const ApptStatusBadge = ({ value, testId }) => (
  <Chip tone={APPT_TONE[value] || "zinc"} testId={testId}>{(value || "").replace(/_/g, " ")}</Chip>
);

export const SourceBadge = ({ createdBy, testId }) =>
  createdBy === "ai" ? (
    <span data-testid={testId} className="inline-flex items-center gap-1 rounded-sm border border-emerald-400/30 bg-emerald-400/5 px-2 py-0.5 font-mono-data text-[10px] uppercase tracking-[0.1em] text-emerald-400">
      <Robot size={11} /> AI booked
    </span>
  ) : (
    <span data-testid={testId} className="inline-flex items-center gap-1 rounded-sm border border-white/10 px-2 py-0.5 font-mono-data text-[10px] uppercase tracking-[0.1em] text-zinc-500">
      <User size={11} /> manual
    </span>
  );

export const CancellationBadge = ({ count, testId }) =>
  count >= 2 ? (
    <span data-testid={testId} className="inline-flex items-center gap-1 rounded-sm border border-red-400/30 bg-red-400/5 px-2 py-0.5 font-mono-data text-[10px] uppercase tracking-[0.1em] text-red-400">
      <Warning size={11} weight="fill" /> {count} cancellations
    </span>
  ) : null;

export const LOCATION_LABELS = {
  phone: "Phone", video_zoom: "Zoom", video_meet: "Google Meet",
  video_teams: "Teams", in_office: "In office",
};

// ---- Practice-timezone helpers (stored times are UTC ISO) ----

export const fmtTzTime = (iso, tz = DEFAULT_TZ) =>
  new Date(iso).toLocaleTimeString("en-AU", { timeZone: tz, hour: "numeric", minute: "2-digit" });

export const fmtTzDate = (iso, tz = DEFAULT_TZ) =>
  new Date(iso).toLocaleDateString("en-AU", { timeZone: tz, weekday: "short", day: "numeric", month: "short", year: "numeric" });

export const fmtTzDateTime = (iso, tz = DEFAULT_TZ) => `${fmtTzDate(iso, tz)}, ${fmtTzTime(iso, tz)}`;

// Returns { date: "YYYY-MM-DD", minutes: minutes-past-midnight } in the given timezone
export const tzParts = (iso, tz = DEFAULT_TZ) => {
  const parts = new Intl.DateTimeFormat("en-CA", {
    timeZone: tz, year: "numeric", month: "2-digit", day: "2-digit",
    hour: "2-digit", minute: "2-digit", hour12: false,
  }).formatToParts(new Date(iso));
  const get = (t) => parts.find((p) => p.type === t)?.value;
  return {
    date: `${get("year")}-${get("month")}-${get("day")}`,
    minutes: (parseInt(get("hour"), 10) % 24) * 60 + parseInt(get("minute"), 10),
  };
};

// Local Date -> "YYYY-MM-DD"
export const ymd = (d) =>
  `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
