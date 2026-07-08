import { useCallback, useEffect, useMemo, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { Plus, Gear, CaretLeft, CaretRight, Robot } from "@phosphor-icons/react";
import api from "../lib/api";
import { useAuth, ADMIN_ROLES } from "../context/AuthContext";
import { BookAppointmentDialog } from "../components/BookAppointmentDialog";
import { AppointmentDetailDialog } from "../components/AppointmentDetailDialog";
import {
  ApptStatusBadge, SourceBadge, tzParts, ymd, fmtTzTime, fmtTzDateTime,
  LOCATION_LABELS, DEFAULT_TZ,
} from "../components/AppointmentBadges";
import {
  Select, SelectContent, SelectItem, SelectTrigger, SelectValue,
} from "../components/ui/select";

const BOOKING_ROLES = ["super_admin", "practice_admin", "reception_manager", "accountant"];
const DAY_LABELS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
const STATUSES = ["scheduled", "confirmed", "completed", "cancelled", "rescheduled", "no_show"];
const CAL_START_MIN = 7 * 60;
const CAL_END_MIN = 19 * 60;
const HOUR_PX = 56;
const HOURS = [...Array((CAL_END_MIN - CAL_START_MIN) / 60)].map((_, i) => 7 + i);

const hourLabel = (h) => (h === 12 ? "12 PM" : h > 12 ? `${h - 12} PM` : `${h} AM`);
const startOfWeek = (d) => { const r = new Date(d); r.setHours(0, 0, 0, 0); r.setDate(r.getDate() - ((r.getDay() + 6) % 7)); return r; };
const addDays = (d, n) => { const r = new Date(d); r.setDate(r.getDate() + n); return r; };
const selectCls = "h-8 w-full border-zinc-800 bg-zinc-900 text-xs text-zinc-200 focus:ring-0 focus:border-zinc-400";

function EventChip({ e, tz, onClick }) {
  const top = ((Math.max(e._startMin, CAL_START_MIN) - CAL_START_MIN) / 60) * HOUR_PX;
  const height = Math.max(22, ((Math.min(e._endMin, CAL_END_MIN) - Math.max(e._startMin, CAL_START_MIN)) / 60) * HOUR_PX - 2);
  const color = e.type_color || "#10B981";
  return (
    <button
      data-testid={`appt-event-${e.id}`}
      onClick={onClick}
      className="absolute inset-x-0.5 overflow-hidden rounded-sm px-1.5 py-0.5 text-left transition-opacity duration-150 hover:opacity-75"
      style={{ top, height, backgroundColor: `${color}26`, borderLeft: `2px solid ${color}` }}
    >
      <p className="flex items-center gap-1 truncate font-mono-data text-[9px] text-zinc-400">
        {fmtTzTime(e.start, tz)}
        {e.created_by === "ai" && <Robot size={10} weight="fill" className="shrink-0 text-emerald-400" />}
      </p>
      <p className="truncate text-[11px] leading-tight text-zinc-200">{e.contact_name || "—"}</p>
      <p className="truncate text-[9px] text-zinc-500">{e.type_name}</p>
    </button>
  );
}

export default function AppointmentsPage() {
  const { user } = useAuth();
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();

  const [view, setView] = useState("week");
  const [anchor, setAnchor] = useState(new Date());
  const [filters, setFiltersRaw] = useState({ staff: "all", type: "all", status: "all" });
  const [events, setEvents] = useState([]);
  const [list, setList] = useState({ items: [], total: 0, page: 1, pages: 1 });
  const [page, setPage] = useState(1);
  const [types, setTypes] = useState([]);
  const [staffUsers, setStaffUsers] = useState([]);
  const [practice, setPractice] = useState(null);
  const [bookOpen, setBookOpen] = useState(false);
  const [detailId, setDetailId] = useState(null);

  const setFilters = (f) => { setFiltersRaw(f); setPage(1); };
  const tz = practice?.timezone || DEFAULT_TZ;
  const holidayMap = useMemo(() => {
    const hs = practice?.settings?.public_holidays || [];
    return Object.fromEntries(hs.map((h) => [h.date, h.name]));
  }, [practice]);

  useEffect(() => {
    api.get("/appointment-types").then((r) => setTypes(r.data)).catch(() => {});
    api.get("/users").then((r) => setStaffUsers(r.data.filter((u) => u.role !== "super_admin"))).catch(() => {});
    api.get("/practices/current").then((r) => setPractice(r.data)).catch(() => {});
  }, []);

  useEffect(() => {
    const qid = searchParams.get("appointment");
    if (qid) setDetailId(qid);
  }, [searchParams]);

  const range = useMemo(() => {
    if (view === "month") {
      const gridStart = startOfWeek(new Date(anchor.getFullYear(), anchor.getMonth(), 1));
      return { start: gridStart, end: addDays(gridStart, 42) };
    }
    const ws = startOfWeek(anchor);
    return { start: ws, end: addDays(ws, 7) };
  }, [view, anchor]);

  const filterParams = useCallback(() => {
    const p = {};
    if (filters.staff !== "all") p.staff_id = filters.staff;
    if (filters.type !== "all") p.appointment_type_id = filters.type;
    if (filters.status !== "all") p.status = filters.status;
    return p;
  }, [filters]);

  const loadEvents = useCallback(() => {
    api.get("/appointments", {
      params: {
        date_from: ymd(addDays(range.start, -1)),
        date_to: ymd(addDays(range.end, 1)),
        limit: 500,
        ...filterParams(),
      },
    }).then((r) => setEvents(r.data.items)).catch(() => {});
  }, [range, filterParams]);

  const loadList = useCallback(() => {
    api.get("/appointments", { params: { page, limit: 25, ...filterParams() } })
      .then((r) => setList(r.data)).catch(() => {});
  }, [page, filterParams]);

  useEffect(() => { loadEvents(); }, [loadEvents]);
  useEffect(() => { loadList(); }, [loadList]);
  const reload = () => { loadEvents(); loadList(); };

  const eventsByDate = useMemo(() => {
    const m = {};
    for (const e of events) {
      if (filters.status === "all" && (e.status === "cancelled" || e.status === "rescheduled")) continue;
      const p = tzParts(e.start, tz);
      const pe = tzParts(e.end, tz);
      const item = { ...e, _startMin: p.minutes, _endMin: pe.date === p.date ? pe.minutes : CAL_END_MIN };
      (m[p.date] = m[p.date] || []).push(item);
    }
    Object.values(m).forEach((arr) => arr.sort((a, b) => a._startMin - b._startMin));
    return m;
  }, [events, filters.status, tz]);

  const todayStr = tzParts(new Date().toISOString(), tz).date;
  const weekDays = useMemo(() => [...Array(7)].map((_, i) => addDays(startOfWeek(anchor), i)), [anchor]);
  const monthDays = useMemo(() => [...Array(42)].map((_, i) => addDays(range.start, i)), [range.start]);

  const navPeriod = (dir) => {
    if (view === "month") setAnchor(new Date(anchor.getFullYear(), anchor.getMonth() + dir, 1));
    else setAnchor(addDays(anchor, 7 * dir));
  };

  const periodLabel = view === "month"
    ? anchor.toLocaleDateString("en-AU", { month: "long", year: "numeric" })
    : `${weekDays[0].toLocaleDateString("en-AU", { day: "numeric", month: "short" })} – ${weekDays[6].toLocaleDateString("en-AU", { day: "numeric", month: "short", year: "numeric" })}`;

  const openDetail = (id) => setDetailId(id);
  const closeDetail = (v) => {
    if (!v) {
      setDetailId(null);
      if (searchParams.get("appointment")) setSearchParams({}, { replace: true });
    }
  };

  const canBook = BOOKING_ROLES.includes(user.role);
  const isAdmin = ADMIN_ROLES.includes(user.role);

  return (
    <div className="px-8 py-8" data-testid="appointments-page">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="font-heading text-3xl font-medium tracking-tight">Appointments</h1>
          <p className="mt-1 text-sm text-zinc-500">Times shown in {tz}. AI-booked slots come straight from live availability.</p>
        </div>
        <div className="flex gap-2">
          {isAdmin && (
            <button data-testid="appts-settings-button" onClick={() => navigate("/appointments/settings")}
              className="flex h-9 items-center gap-2 rounded-md border border-white/10 px-4 text-sm text-zinc-200 transition-colors duration-150 hover:bg-white/5">
              <Gear size={15} /> Types & availability
            </button>
          )}
          {canBook && (
            <button data-testid="appts-new-button" onClick={() => setBookOpen(true)}
              className="flex h-9 items-center gap-2 rounded-md bg-emerald-500 px-4 text-sm font-medium text-zinc-950 transition-colors duration-150 hover:bg-emerald-400">
              <Plus size={15} weight="bold" /> New appointment
            </button>
          )}
        </div>
      </div>

      {/* Controls */}
      <div className="mt-6 flex flex-wrap items-center gap-3">
        <div className="flex gap-1 rounded-md border border-white/10 p-1">
          {[["week", "Week"], ["month", "Month"], ["list", "List"]].map(([v, l]) => (
            <button key={v} data-testid={`appts-view-${v}`} onClick={() => setView(v)}
              className={`h-7 rounded px-3 text-xs transition-colors duration-150 ${view === v ? "bg-white/10 text-white" : "text-zinc-500 hover:text-zinc-300"}`}>
              {l}
            </button>
          ))}
        </div>
        {view !== "list" && (
          <div className="flex items-center gap-1">
            <button data-testid="appts-prev" onClick={() => navPeriod(-1)} className="flex h-8 w-8 items-center justify-center rounded-md border border-white/10 text-zinc-400 transition-colors duration-150 hover:bg-white/5 hover:text-white"><CaretLeft size={13} /></button>
            <button data-testid="appts-today" onClick={() => setAnchor(new Date())} className="h-8 rounded-md border border-white/10 px-3 text-xs text-zinc-300 transition-colors duration-150 hover:bg-white/5">Today</button>
            <button data-testid="appts-next" onClick={() => navPeriod(1)} className="flex h-8 w-8 items-center justify-center rounded-md border border-white/10 text-zinc-400 transition-colors duration-150 hover:bg-white/5 hover:text-white"><CaretRight size={13} /></button>
            <span className="ml-2 font-mono-data text-xs text-zinc-400" data-testid="appts-period-label">{periodLabel}</span>
          </div>
        )}
        <div className="ml-auto flex gap-2">
          <div className="w-40">
            <Select value={filters.staff} onValueChange={(v) => setFilters({ ...filters, staff: v })}>
              <SelectTrigger data-testid="appts-filter-staff" className={selectCls}><SelectValue /></SelectTrigger>
              <SelectContent className="border-white/10 bg-[#1C1C1F] text-zinc-200">
                <SelectItem value="all">All staff</SelectItem>
                {staffUsers.map((u) => <SelectItem key={u.id} value={u.id}>{u.name}</SelectItem>)}
              </SelectContent>
            </Select>
          </div>
          <div className="w-44">
            <Select value={filters.type} onValueChange={(v) => setFilters({ ...filters, type: v })}>
              <SelectTrigger data-testid="appts-filter-type" className={selectCls}><SelectValue /></SelectTrigger>
              <SelectContent className="border-white/10 bg-[#1C1C1F] text-zinc-200">
                <SelectItem value="all">All types</SelectItem>
                {types.map((t) => <SelectItem key={t.id} value={t.id}>{t.name}</SelectItem>)}
              </SelectContent>
            </Select>
          </div>
          <div className="w-36">
            <Select value={filters.status} onValueChange={(v) => setFilters({ ...filters, status: v })}>
              <SelectTrigger data-testid="appts-filter-status" className={selectCls}><SelectValue /></SelectTrigger>
              <SelectContent className="border-white/10 bg-[#1C1C1F] text-zinc-200">
                <SelectItem value="all">All statuses</SelectItem>
                {STATUSES.map((s) => <SelectItem key={s} value={s}>{s.replace(/_/g, " ")}</SelectItem>)}
              </SelectContent>
            </Select>
          </div>
        </div>
      </div>

      {/* WEEK VIEW */}
      {view === "week" && (
        <div className="mt-4 overflow-x-auto rounded-md border border-white/10 bg-[#141416]" data-testid="week-grid">
          <div className="grid min-w-[920px] grid-cols-[56px_repeat(7,1fr)]">
            <div className="border-b border-white/10" />
            {weekDays.map((d) => {
              const ds = ymd(d);
              const holiday = holidayMap[ds];
              const isToday = ds === todayStr;
              return (
                <div key={ds} className={`border-b border-l border-white/10 px-2 py-2 ${holiday ? "bg-red-400/5" : ""}`} data-testid={`week-day-header-${ds}`}>
                  <p className={`text-xs ${isToday ? "font-medium text-emerald-400" : "text-zinc-400"}`}>
                    {DAY_LABELS[(d.getDay() + 6) % 7]} <span className="font-mono-data">{d.getDate()}</span>
                  </p>
                  {holiday && <p className="mt-0.5 truncate font-mono-data text-[9px] uppercase tracking-[0.1em] text-red-400" data-testid={`holiday-${ds}`}>{holiday}</p>}
                </div>
              );
            })}
            {/* time gutter */}
            <div>
              {HOURS.map((h) => (
                <div key={h} className="relative border-b border-white/5" style={{ height: HOUR_PX }}>
                  <span className="absolute right-2 top-1 font-mono-data text-[9px] text-zinc-600">{hourLabel(h)}</span>
                </div>
              ))}
            </div>
            {weekDays.map((d) => {
              const ds = ymd(d);
              const dayEvents = eventsByDate[ds] || [];
              return (
                <div key={ds} className={`relative border-l border-white/10 ${holidayMap[ds] ? "bg-red-400/5" : ""}`}
                  style={{ height: ((CAL_END_MIN - CAL_START_MIN) / 60) * HOUR_PX }}>
                  {HOURS.map((h) => <div key={h} className="border-b border-white/5" style={{ height: HOUR_PX }} />)}
                  {dayEvents.map((e) => <EventChip key={e.id} e={e} tz={tz} onClick={() => openDetail(e.id)} />)}
                </div>
              );
            })}
          </div>
        </div>
      )}

      {/* MONTH VIEW */}
      {view === "month" && (
        <div className="mt-4 overflow-hidden rounded-md border border-white/10 bg-[#141416]" data-testid="month-grid">
          <div className="grid grid-cols-7 border-b border-white/10">
            {DAY_LABELS.map((d) => (
              <p key={d} className="px-2 py-2 text-[10px] font-medium uppercase tracking-[0.15em] text-zinc-600">{d}</p>
            ))}
          </div>
          <div className="grid grid-cols-7">
            {monthDays.map((d) => {
              const ds = ymd(d);
              const inMonth = d.getMonth() === anchor.getMonth();
              const holiday = holidayMap[ds];
              const isToday = ds === todayStr;
              const dayEvents = eventsByDate[ds] || [];
              return (
                <div key={ds} data-testid={`month-day-${ds}`}
                  className={`min-h-[104px] border-b border-r border-white/5 p-1.5 ${inMonth ? "" : "opacity-40"} ${holiday ? "bg-red-400/5" : ""}`}>
                  <div className="flex items-center justify-between gap-1">
                    <span className={`font-mono-data text-[11px] ${isToday ? "flex h-5 w-5 items-center justify-center rounded-full bg-emerald-400 text-zinc-950" : "text-zinc-500"}`}>{d.getDate()}</span>
                    {holiday && <span className="truncate font-mono-data text-[8px] uppercase tracking-[0.05em] text-red-400">{holiday}</span>}
                  </div>
                  <div className="mt-1 space-y-0.5">
                    {dayEvents.slice(0, 3).map((e) => (
                      <button key={e.id} data-testid={`month-event-${e.id}`} onClick={() => openDetail(e.id)}
                        className="flex w-full items-center gap-1 rounded-sm px-1 py-0.5 text-left transition-colors duration-150 hover:bg-white/5">
                        <span className="h-1.5 w-1.5 shrink-0 rounded-full" style={{ backgroundColor: e.type_color || "#10B981" }} />
                        <span className="truncate text-[10px] text-zinc-300">{fmtTzTime(e.start, tz)} {e.contact_name || ""}</span>
                        {e.created_by === "ai" && <Robot size={9} weight="fill" className="shrink-0 text-emerald-400" />}
                      </button>
                    ))}
                    {dayEvents.length > 3 && (
                      <button onClick={() => { setAnchor(new Date(d)); setView("week"); }}
                        className="px-1 font-mono-data text-[9px] text-zinc-500 transition-colors duration-150 hover:text-zinc-300">
                        +{dayEvents.length - 3} more
                      </button>
                    )}
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      )}

      {/* LIST VIEW */}
      {view === "list" && (
        <div className="mt-4 overflow-x-auto rounded-md border border-white/10 bg-[#141416]" data-testid="appts-list-table">
          <table className="w-full min-w-[860px] text-sm">
            <thead>
              <tr className="border-b border-white/10 text-left">
                {["When", "Contact", "Type", "Staff", "Location", "Source", "Status"].map((h) => (
                  <th key={h} className="px-4 py-2.5 text-[10px] font-medium uppercase tracking-[0.15em] text-zinc-600">{h}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {list.items.length === 0 ? (
                <tr><td colSpan={7} className="px-4 py-10 text-center font-mono-data text-[10px] uppercase tracking-[0.15em] text-zinc-600">// no appointments match these filters</td></tr>
              ) : (
                list.items.map((a) => (
                  <tr key={a.id} data-testid={`list-row-${a.id}`} onClick={() => openDetail(a.id)}
                    className="cursor-pointer border-b border-white/5 transition-colors duration-150 hover:bg-white/5">
                    <td className="px-4 py-3 font-mono-data text-xs text-zinc-300">{fmtTzDateTime(a.start, tz)}</td>
                    <td className="px-4 py-3 text-zinc-200">{a.contact_name || "—"}</td>
                    <td className="px-4 py-3">
                      <span className="flex items-center gap-2 text-zinc-300">
                        <span className="h-2 w-2 shrink-0 rounded-full" style={{ backgroundColor: a.type_color || "#10B981" }} />
                        {a.type_name}
                      </span>
                    </td>
                    <td className="px-4 py-3 text-zinc-400">{a.staff_name}</td>
                    <td className="px-4 py-3 text-zinc-400">{LOCATION_LABELS[a.location] || a.location}</td>
                    <td className="px-4 py-3"><SourceBadge createdBy={a.created_by} /></td>
                    <td className="px-4 py-3"><ApptStatusBadge value={a.status} /></td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
          <div className="flex items-center justify-between border-t border-white/10 px-4 py-2.5">
            <p className="font-mono-data text-[10px] text-zinc-600">{list.total} appointments · page {list.page} of {list.pages}</p>
            <div className="flex gap-2">
              <button data-testid="appts-list-prev" disabled={page <= 1} onClick={() => setPage(page - 1)}
                className="h-7 rounded-md border border-white/10 px-3 text-xs text-zinc-300 transition-colors duration-150 hover:bg-white/5 disabled:opacity-40">Prev</button>
              <button data-testid="appts-list-next" disabled={page >= list.pages} onClick={() => setPage(page + 1)}
                className="h-7 rounded-md border border-white/10 px-3 text-xs text-zinc-300 transition-colors duration-150 hover:bg-white/5 disabled:opacity-40">Next</button>
            </div>
          </div>
        </div>
      )}

      <BookAppointmentDialog open={bookOpen} onOpenChange={setBookOpen} onSaved={reload} tz={tz} />
      <AppointmentDetailDialog appointmentId={detailId} open={!!detailId} onOpenChange={closeDetail} onChanged={reload} tz={tz} />
    </div>
  );
}
