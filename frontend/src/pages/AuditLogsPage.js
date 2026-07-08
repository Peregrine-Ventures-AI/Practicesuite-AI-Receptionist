import { useCallback, useEffect, useState } from "react";
import { CaretDown, CaretRight, CaretLeft } from "@phosphor-icons/react";
import api from "../lib/api";
import { Chip, fmtDateTime } from "../components/CallBadges";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "../components/ui/select";

const filterSelectCls = "h-8 w-44 border-zinc-800 bg-zinc-900 text-xs text-zinc-300 focus:ring-0";
const dateCls = "h-8 rounded-md border border-zinc-800 bg-zinc-900 px-2 text-xs text-zinc-200 focus:border-zinc-400 focus:outline-none";
const thCls = "px-4 py-2.5 text-left text-[10px] font-medium uppercase tracking-[0.15em] text-zinc-600";

const FilterSelect = ({ value, onChange, placeholder, options, testId }) => (
  <Select value={value} onValueChange={onChange}>
    <SelectTrigger data-testid={testId} className={filterSelectCls}>
      <SelectValue placeholder={placeholder} />
    </SelectTrigger>
    <SelectContent className="max-h-64 border-white/10 bg-[#1C1C1F] text-zinc-200">
      <SelectItem value="all">{placeholder}</SelectItem>
      {options.map(([v, l]) => <SelectItem key={v} value={v}>{l}</SelectItem>)}
    </SelectContent>
  </Select>
);

export default function AuditLogsPage() {
  const [meta, setMeta] = useState({ actions: [], entity_types: [], users: [] });
  const [filters, setFilters] = useState({ user_id: "all", action: "all", entity_type: "all", date_from: "", date_to: "" });
  const [data, setData] = useState({ items: [], total: 0, page: 1, pages: 1 });
  const [page, setPage] = useState(1);
  const [expanded, setExpanded] = useState(null);

  useEffect(() => {
    api.get("/audit-logs/meta").then((r) => setMeta(r.data)).catch(() => {});
  }, []);

  const load = useCallback(() => {
    const params = { page, limit: 50 };
    Object.entries(filters).forEach(([k, v]) => { if (v && v !== "all") params[k] = v; });
    api.get("/audit-logs", { params }).then((r) => setData(r.data)).catch(() => {});
  }, [filters, page]);
  useEffect(() => { load(); }, [load]);

  const setF = (key) => (v) => { setPage(1); setFilters((f) => ({ ...f, [key]: v })); };

  return (
    <div className="px-8 py-8" data-testid="audit-logs-page">
      <h1 className="font-heading text-3xl font-medium tracking-tight">Audit Logs</h1>
      <p className="mt-1 text-sm text-zinc-500">Every sensitive action recorded since day one — {data.total} events match.</p>

      <div className="mt-5 flex flex-wrap items-center gap-2" data-testid="audit-filters">
        <FilterSelect testId="audit-user-filter" value={filters.user_id} onChange={setF("user_id")} placeholder="All users"
          options={meta.users.map((u) => [u.id, u.name])} />
        <FilterSelect testId="audit-action-filter" value={filters.action} onChange={setF("action")} placeholder="All actions"
          options={meta.actions.map((a) => [a, a.replace(/_/g, " ")])} />
        <FilterSelect testId="audit-entity-filter" value={filters.entity_type} onChange={setF("entity_type")} placeholder="All entities"
          options={meta.entity_types.map((e) => [e, e.replace(/_/g, " ")])} />
        <input type="date" data-testid="audit-date-from" className={dateCls} value={filters.date_from}
          onChange={(e) => setF("date_from")(e.target.value)} />
        <span className="text-xs text-zinc-600">to</span>
        <input type="date" data-testid="audit-date-to" className={dateCls} value={filters.date_to}
          onChange={(e) => setF("date_to")(e.target.value)} />
      </div>

      <div className="mt-4 overflow-x-auto rounded-md border border-white/10 bg-[#141416]">
        <table className="w-full min-w-[880px] text-sm" data-testid="audit-table">
          <thead>
            <tr className="border-b border-white/10">
              <th className={thCls} />
              <th className={thCls}>When</th><th className={thCls}>User</th><th className={thCls}>Action</th>
              <th className={thCls}>Entity</th><th className={thCls}>Entity ID</th>
            </tr>
          </thead>
          <tbody>
            {data.items.length === 0 && (
              <tr><td colSpan={6} className="px-4 py-10 text-center text-zinc-500" data-testid="audit-empty-state">No events match these filters.</td></tr>
            )}
            {data.items.map((log, i) => {
              const key = `${log.timestamp}-${i}`;
              const isOpen = expanded === key;
              return [
                <tr key={key} data-testid={`audit-row-${i}`} onClick={() => setExpanded(isOpen ? null : key)}
                  className="cursor-pointer border-b border-white/5 transition-colors duration-150 hover:bg-white/5">
                  <td className="px-4 py-2 text-zinc-600">{isOpen ? <CaretDown size={12} /> : <CaretRight size={12} />}</td>
                  <td className="px-4 py-2 font-mono-data text-[10px] text-zinc-500">{fmtDateTime(log.timestamp)}</td>
                  <td className="px-4 py-2 text-xs text-zinc-300">{log.user_email || <span className="text-zinc-600">system / webhook</span>}</td>
                  <td className="px-4 py-2"><Chip tone="zinc">{(log.action || "").replace(/_/g, " ")}</Chip></td>
                  <td className="px-4 py-2 font-mono-data text-[10px] uppercase tracking-[0.05em] text-zinc-500">{log.entity_type}</td>
                  <td className="px-4 py-2 font-mono-data text-[10px] text-zinc-600">{(log.entity_id || "—").slice(0, 12)}</td>
                </tr>,
                isOpen && (
                  <tr key={`${key}-detail`} className="border-b border-white/5 bg-black/20">
                    <td />
                    <td colSpan={5} className="px-4 py-3">
                      <pre className="overflow-x-auto rounded bg-black/40 p-3 font-mono-data text-[10px] leading-relaxed text-zinc-400" data-testid="audit-metadata">
{JSON.stringify(log.metadata || {}, null, 2)}
                      </pre>
                    </td>
                  </tr>
                ),
              ];
            })}
          </tbody>
        </table>
      </div>

      <div className="mt-4 flex items-center justify-between">
        <p className="font-mono-data text-[10px] text-zinc-600">page {data.page} of {data.pages} · {data.total} events</p>
        <div className="flex gap-2">
          <button data-testid="audit-prev-page" disabled={page <= 1} onClick={() => setPage((p) => p - 1)}
            className="flex h-8 items-center gap-1 rounded-md border border-white/10 px-3 text-xs text-zinc-300 transition-colors duration-150 hover:bg-white/5 disabled:opacity-40">
            <CaretLeft size={12} /> Prev
          </button>
          <button data-testid="audit-next-page" disabled={page >= data.pages} onClick={() => setPage((p) => p + 1)}
            className="flex h-8 items-center gap-1 rounded-md border border-white/10 px-3 text-xs text-zinc-300 transition-colors duration-150 hover:bg-white/5 disabled:opacity-40">
            Next <CaretRight size={12} />
          </button>
        </div>
      </div>
    </div>
  );
}
