import { useCallback, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Plus, CaretLeft, CaretRight, MagnifyingGlass } from "@phosphor-icons/react";
import api from "../lib/api";
import { useAuth, MANAGER_ROLES } from "../context/AuthContext";
import { ContactFormDialog } from "../components/ContactFormDialog";
import {
  Select, SelectContent, SelectItem, SelectTrigger, SelectValue,
} from "../components/ui/select";

export const TypeBadge = ({ value }) => (
  <span className="inline-block rounded-sm border border-white/20 bg-white/5 px-2 py-0.5 font-mono-data text-[10px] uppercase tracking-[0.1em] text-zinc-300">
    {value}
  </span>
);

const STATUS_COLOR = {
  active: "text-emerald-400 border-emerald-400/30 bg-emerald-400/5",
  prospect: "text-amber-400 border-amber-400/30 bg-amber-400/5",
  inactive: "text-zinc-400 border-white/20 bg-white/5",
  archived: "text-zinc-600 border-white/10 bg-transparent",
};

export const StatusBadge = ({ value }) => (
  <span className={`inline-block rounded-sm border px-2 py-0.5 font-mono-data text-[10px] uppercase tracking-[0.1em] ${STATUS_COLOR[value] || STATUS_COLOR.inactive}`}>
    {value}
  </span>
);

export function contactDisplayName(c) {
  const person = `${c.first_name || ""} ${c.last_name || ""}`.trim();
  return person || c.business_name || "—";
}

const selectCls = "h-9 w-36 border-zinc-800 bg-zinc-900 text-sm text-zinc-200 focus:ring-0 focus:border-zinc-400";

export default function ContactsPage() {
  const { user } = useAuth();
  const navigate = useNavigate();
  const canManage = MANAGER_ROLES.includes(user.role);

  const [data, setData] = useState({ items: [], total: 0, page: 1, pages: 1 });
  const [search, setSearch] = useState("");
  const [type, setType] = useState("all");
  const [status, setStatus] = useState("all");
  const [page, setPage] = useState(1);
  const [formOpen, setFormOpen] = useState(false);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    setLoading(true);
    const params = { page, limit: 15 };
    if (search.trim()) params.search = search.trim();
    if (type !== "all") params.contact_type = type;
    if (status !== "all") params.client_status = status;
    const { data } = await api.get("/contacts", { params });
    setData(data);
    setLoading(false);
  }, [page, search, type, status]);

  useEffect(() => {
    const t = setTimeout(load, search ? 300 : 0);
    return () => clearTimeout(t);
  }, [load, search]);

  return (
    <div className="px-8 py-8">
      <div className="flex items-end justify-between">
        <div>
          <h1 className="font-heading text-3xl font-medium tracking-tight">Contacts</h1>
          <p className="mt-1 text-sm text-zinc-500" data-testid="contacts-total-count">
            {data.total} record{data.total === 1 ? "" : "s"}
          </p>
        </div>
        {canManage && (
          <button
            data-testid="contacts-new-button"
            onClick={() => setFormOpen(true)}
            className="flex h-9 items-center gap-2 rounded-md bg-zinc-50 px-4 text-sm font-medium text-zinc-950 transition-colors duration-150 hover:bg-white"
          >
            <Plus size={15} weight="bold" /> New contact
          </button>
        )}
      </div>

      {/* Toolbar */}
      <div className="mt-6 flex flex-wrap items-center gap-3">
        <div className="relative w-72">
          <MagnifyingGlass size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-zinc-500" />
          <input
            data-testid="contacts-search-input"
            placeholder="Search name, phone, email, business…"
            value={search}
            onChange={(e) => { setSearch(e.target.value); setPage(1); }}
            className="h-9 w-full rounded-md border border-zinc-800 bg-zinc-900 pl-9 pr-3 text-sm text-zinc-200 placeholder:text-zinc-600 focus:border-zinc-400 focus:outline-none"
          />
        </div>
        <Select value={type} onValueChange={(v) => { setType(v); setPage(1); }}>
          <SelectTrigger data-testid="contacts-type-filter" className={selectCls}><SelectValue /></SelectTrigger>
          <SelectContent className="border-white/10 bg-[#1C1C1F] text-zinc-200">
            <SelectItem value="all">All types</SelectItem>
            {["client", "lead", "supplier", "unknown"].map((v) => (
              <SelectItem key={v} value={v}>{v}</SelectItem>
            ))}
          </SelectContent>
        </Select>
        <Select value={status} onValueChange={(v) => { setStatus(v); setPage(1); }}>
          <SelectTrigger data-testid="contacts-status-filter" className={selectCls}><SelectValue /></SelectTrigger>
          <SelectContent className="border-white/10 bg-[#1C1C1F] text-zinc-200">
            <SelectItem value="all">All statuses</SelectItem>
            {["active", "prospect", "inactive", "archived"].map((v) => (
              <SelectItem key={v} value={v}>{v}</SelectItem>
            ))}
          </SelectContent>
        </Select>
      </div>

      {/* Table */}
      <div className="mt-5 overflow-hidden rounded-md border border-white/10">
        <table className="w-full border-collapse text-sm" data-testid="contacts-table">
          <thead>
            <tr className="border-b border-white/10 bg-[#141416]">
              {["Name", "Business", "Type", "Status", "Phone", "Email", "Entity"].map((h) => (
                <th key={h} className="px-4 py-2.5 text-left text-xs font-medium uppercase tracking-[0.12em] text-zinc-500">{h}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {loading ? (
              <tr><td colSpan={7} className="px-4 py-10 text-center text-zinc-500">Loading…</td></tr>
            ) : data.items.length === 0 ? (
              <tr><td colSpan={7} className="px-4 py-10 text-center text-zinc-500" data-testid="contacts-empty-state">No contacts found.</td></tr>
            ) : (
              data.items.map((c) => (
                <tr
                  key={c.id}
                  data-testid={`contact-row-${c.id}`}
                  onClick={() => navigate(`/contacts/${c.id}`)}
                  className="h-10 cursor-pointer border-b border-white/5 transition-colors duration-150 hover:bg-white/5"
                >
                  <td className="px-4 py-2 text-zinc-200">{contactDisplayName(c)}</td>
                  <td className="px-4 py-2 text-zinc-400">{c.business_name || "—"}</td>
                  <td className="px-4 py-2"><TypeBadge value={c.contact_type} /></td>
                  <td className="px-4 py-2"><StatusBadge value={c.client_status} /></td>
                  <td className="px-4 py-2 font-mono-data text-xs text-zinc-400">{c.mobile || c.phone || "—"}</td>
                  <td className="px-4 py-2 text-zinc-400">{c.email || "—"}</td>
                  <td className="px-4 py-2 text-zinc-500">{c.entity_type.replace("_", " ")}</td>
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
          <button
            data-testid="contacts-prev-page"
            disabled={page <= 1}
            onClick={() => setPage((p) => p - 1)}
            className="flex h-8 items-center gap-1 rounded-md border border-white/10 px-3 text-xs text-zinc-300 transition-colors duration-150 hover:bg-white/5 disabled:cursor-not-allowed disabled:opacity-40"
          >
            <CaretLeft size={12} /> Prev
          </button>
          <button
            data-testid="contacts-next-page"
            disabled={page >= data.pages}
            onClick={() => setPage((p) => p + 1)}
            className="flex h-8 items-center gap-1 rounded-md border border-white/10 px-3 text-xs text-zinc-300 transition-colors duration-150 hover:bg-white/5 disabled:cursor-not-allowed disabled:opacity-40"
          >
            Next <CaretRight size={12} />
          </button>
        </div>
      </div>

      <ContactFormDialog open={formOpen} onOpenChange={setFormOpen} contact={null} onSaved={load} />
    </div>
  );
}
