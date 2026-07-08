import { useCallback, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { PhoneCall, CaretLeft, CaretRight, MagnifyingGlass, LightningSlash } from "@phosphor-icons/react";
import api from "../lib/api";
import { useAuth, MANAGER_ROLES } from "../context/AuthContext";
import { SimulateCallDialog } from "../components/SimulateCallDialog";
import {
  CategoryBadge, OutcomeBadge, SentimentBadge, PriorityBadge, MatchBadge, fmtDateTime, fmtDuration,
} from "../components/CallBadges";
import {
  Select, SelectContent, SelectItem, SelectTrigger, SelectValue,
} from "../components/ui/select";

const CATEGORIES = ["new_client_enquiry", "existing_client_enquiry", "tax_return_appointment", "bas_appointment",
  "bookkeeping_enquiry", "payroll_enquiry", "smsf_enquiry", "compliance_enquiry", "ato_debt_enquiry",
  "document_request", "invoice_payment_enquiry", "complaint", "urgent_matter", "supplier_call", "spam", "other"];
const OUTCOMES = ["resolved", "appointment_booked", "message_taken", "escalated", "callback_requested", "no_action"];
const PRIORITIES = ["urgent", "high", "normal", "low"];
const SENTIMENTS = ["positive", "neutral", "negative", "frustrated"];

const selectCls = "h-9 w-40 border-zinc-800 bg-zinc-900 text-xs text-zinc-200 focus:ring-0 focus:border-zinc-400";
const dateCls = "h-9 rounded-md border border-zinc-800 bg-zinc-900 px-2 text-xs text-zinc-300 focus:border-zinc-400 focus:outline-none";

function FilterSelect({ value, onChange, placeholder, options, testId }) {
  return (
    <Select value={value} onValueChange={onChange}>
      <SelectTrigger data-testid={testId} className={selectCls}><SelectValue placeholder={placeholder} /></SelectTrigger>
      <SelectContent className="max-h-60 border-white/10 bg-[#1C1C1F] text-zinc-200">
        <SelectItem value="all">{placeholder}</SelectItem>
        {options.map((o) => (
          <SelectItem key={o} value={o}>{o.replace(/_/g, " ")}</SelectItem>
        ))}
      </SelectContent>
    </Select>
  );
}

export default function CallsPage() {
  const { user } = useAuth();
  const navigate = useNavigate();
  const canSimulate = MANAGER_ROLES.includes(user.role);

  const [data, setData] = useState({ items: [], total: 0, page: 1, pages: 1 });
  const [filters, setFilters] = useState({
    search: "", category: "all", outcome: "all", priority: "all", sentiment: "all",
    direction: "all", date_from: "", date_to: "", requires_action: false,
  });
  const [page, setPage] = useState(1);
  const [simOpen, setSimOpen] = useState(false);
  const [loading, setLoading] = useState(true);

  const setF = (key) => (v) => { setFilters((f) => ({ ...f, [key]: v })); setPage(1); };

  const load = useCallback(async () => {
    setLoading(true);
    const params = { page, limit: 15 };
    if (filters.search.trim()) params.search = filters.search.trim();
    ["category", "outcome", "priority", "sentiment", "direction"].forEach((k) => {
      if (filters[k] !== "all") params[k] = filters[k];
    });
    if (filters.date_from) params.date_from = filters.date_from;
    if (filters.date_to) params.date_to = filters.date_to;
    if (filters.requires_action) params.requires_action = true;
    const { data } = await api.get("/calls", { params });
    setData(data);
    setLoading(false);
  }, [page, filters]);

  useEffect(() => {
    const t = setTimeout(load, filters.search ? 300 : 0);
    return () => clearTimeout(t);
  }, [load, filters.search]);

  return (
    <div className="px-8 py-8">
      <div className="flex items-end justify-between">
        <div>
          <h1 className="font-heading text-3xl font-medium tracking-tight">Calls</h1>
          <p className="mt-1 text-sm text-zinc-500" data-testid="calls-total-count">{data.total} call{data.total === 1 ? "" : "s"}</p>
        </div>
        {canSimulate && (
          <button
            data-testid="simulate-call-button"
            onClick={() => setSimOpen(true)}
            className="flex h-9 items-center gap-2 rounded-md bg-emerald-500 px-4 text-sm font-medium text-zinc-950 transition-colors duration-150 hover:bg-emerald-400"
          >
            <PhoneCall size={15} weight="bold" /> Simulate incoming call
          </button>
        )}
      </div>

      {/* Filters */}
      <div className="mt-6 flex flex-wrap items-center gap-2">
        <div className="relative w-56">
          <MagnifyingGlass size={13} className="absolute left-3 top-1/2 -translate-y-1/2 text-zinc-500" />
          <input
            data-testid="calls-search-input"
            placeholder="Caller name or phone…"
            value={filters.search}
            onChange={(e) => setF("search")(e.target.value)}
            className="h-9 w-full rounded-md border border-zinc-800 bg-zinc-900 pl-8 pr-3 text-xs text-zinc-200 placeholder:text-zinc-600 focus:border-zinc-400 focus:outline-none"
          />
        </div>
        <FilterSelect testId="calls-category-filter" value={filters.category} onChange={setF("category")} placeholder="All categories" options={CATEGORIES} />
        <FilterSelect testId="calls-outcome-filter" value={filters.outcome} onChange={setF("outcome")} placeholder="All outcomes" options={OUTCOMES} />
        <FilterSelect testId="calls-priority-filter" value={filters.priority} onChange={setF("priority")} placeholder="All priorities" options={PRIORITIES} />
        <FilterSelect testId="calls-sentiment-filter" value={filters.sentiment} onChange={setF("sentiment")} placeholder="All sentiments" options={SENTIMENTS} />
        <FilterSelect testId="calls-direction-filter" value={filters.direction} onChange={setF("direction")} placeholder="All directions" options={["inbound", "outbound"]} />
        <input data-testid="calls-date-from" type="date" className={dateCls} value={filters.date_from} onChange={(e) => setF("date_from")(e.target.value)} />
        <input data-testid="calls-date-to" type="date" className={dateCls} value={filters.date_to} onChange={(e) => setF("date_to")(e.target.value)} />
        <button
          data-testid="calls-requires-action-filter"
          onClick={() => setF("requires_action")(!filters.requires_action)}
          className={`flex h-9 items-center gap-1.5 rounded-md border px-3 text-xs transition-colors duration-150 ${
            filters.requires_action
              ? "border-amber-400/40 bg-amber-400/10 text-amber-400"
              : "border-white/10 text-zinc-400 hover:bg-white/5"
          }`}
        >
          <LightningSlash size={13} /> Requires action
        </button>
      </div>

      {/* Table */}
      <div className="mt-5 overflow-x-auto rounded-md border border-white/10">
        <table className="w-full border-collapse text-sm" data-testid="calls-table">
          <thead>
            <tr className="border-b border-white/10 bg-[#141416]">
              {["Time", "Caller", "Contact", "Category", "Outcome", "Sentiment", "Priority", "Assigned", "Tasks", "Dur."].map((h) => (
                <th key={h} className="whitespace-nowrap px-3 py-2.5 text-left text-[10px] font-medium uppercase tracking-[0.12em] text-zinc-500">{h}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {loading ? (
              <tr><td colSpan={10} className="px-4 py-10 text-center text-zinc-500">Loading…</td></tr>
            ) : data.items.length === 0 ? (
              <tr><td colSpan={10} className="px-4 py-10 text-center text-zinc-500" data-testid="calls-empty-state">No calls found.</td></tr>
            ) : (
              data.items.map((c) => (
                <tr
                  key={c.id}
                  data-testid={`call-row-${c.id}`}
                  onClick={() => navigate(`/calls/${c.id}`)}
                  className="cursor-pointer border-b border-white/5 transition-colors duration-150 hover:bg-white/5"
                >
                  <td className="whitespace-nowrap px-3 py-2 text-xs text-zinc-500">{fmtDateTime(c.created_at)}</td>
                  <td className="px-3 py-2">
                    <p className="text-zinc-200">{c.caller_name || "Unknown"}</p>
                    <p className="font-mono-data text-[10px] text-zinc-600">{c.caller_phone || "—"}</p>
                  </td>
                  <td className="px-3 py-2"><MatchBadge contactType={c.contact_type} /></td>
                  <td className="px-3 py-2"><CategoryBadge value={c.category} /></td>
                  <td className="px-3 py-2"><OutcomeBadge value={c.outcome} /></td>
                  <td className="px-3 py-2"><SentimentBadge value={c.sentiment} /></td>
                  <td className="px-3 py-2"><PriorityBadge value={c.priority} /></td>
                  <td className="px-3 py-2 text-xs text-zinc-400">{c.assigned_to_name || "—"}</td>
                  <td className="px-3 py-2">
                    {c.open_tasks_count > 0 ? (
                      <span className="font-mono-data text-xs text-amber-400" data-testid={`call-open-tasks-${c.id}`}>{c.open_tasks_count} open</span>
                    ) : (
                      <span className="font-mono-data text-xs text-zinc-600">0</span>
                    )}
                  </td>
                  <td className="px-3 py-2 font-mono-data text-xs text-zinc-500">{fmtDuration(c.duration_seconds)}</td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>

      {/* Pagination */}
      <div className="mt-4 flex items-center justify-between">
        <p className="text-xs text-zinc-500">Page {data.page} of {data.pages}</p>
        <div className="flex gap-2">
          <button data-testid="calls-prev-page" disabled={page <= 1} onClick={() => setPage((p) => p - 1)}
            className="flex h-8 items-center gap-1 rounded-md border border-white/10 px-3 text-xs text-zinc-300 transition-colors duration-150 hover:bg-white/5 disabled:cursor-not-allowed disabled:opacity-40">
            <CaretLeft size={12} /> Prev
          </button>
          <button data-testid="calls-next-page" disabled={page >= data.pages} onClick={() => setPage((p) => p + 1)}
            className="flex h-8 items-center gap-1 rounded-md border border-white/10 px-3 text-xs text-zinc-300 transition-colors duration-150 hover:bg-white/5 disabled:cursor-not-allowed disabled:opacity-40">
            Next <CaretRight size={12} />
          </button>
        </div>
      </div>

      <SimulateCallDialog open={simOpen} onOpenChange={setSimOpen} onCompleted={load} />
    </div>
  );
}
