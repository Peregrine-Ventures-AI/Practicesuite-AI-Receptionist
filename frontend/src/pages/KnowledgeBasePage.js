import { useCallback, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Plus, MagnifyingGlass, Robot } from "@phosphor-icons/react";
import api from "../lib/api";
import { useAuth } from "../context/AuthContext";
import { Chip } from "../components/CallBadges";
import {
  Select, SelectContent, SelectItem, SelectTrigger, SelectValue,
} from "../components/ui/select";

export const KB_STATUS_TONE = { draft: "zinc", pending_approval: "amber", approved: "emerald", archived: "dim" };
export const KbStatusBadge = ({ value, testId }) => (
  <Chip tone={KB_STATUS_TONE[value] || "zinc"} testId={testId}>{(value || "").replace(/_/g, " ")}</Chip>
);

const MANAGER_ROLES = ["super_admin", "practice_admin", "reception_manager"];
const STATUSES = ["draft", "pending_approval", "approved", "archived"];
const selectCls = "h-9 w-full border-zinc-800 bg-zinc-900 text-sm text-zinc-200 focus:ring-0 focus:border-zinc-400";
const thCls = "px-4 py-2.5 text-left text-[10px] font-medium uppercase tracking-[0.15em] text-zinc-600";

export default function KnowledgeBasePage() {
  const { user } = useAuth();
  const navigate = useNavigate();
  const [data, setData] = useState({ items: [], total: 0, page: 1, pages: 1 });
  const [categories, setCategories] = useState([]);
  const [search, setSearch] = useState("");
  const [category, setCategory] = useState("all");
  const [status, setStatus] = useState("all");
  const [page, setPage] = useState(1);

  useEffect(() => {
    api.get("/kb/categories").then((r) => setCategories(r.data)).catch(() => {});
  }, []);

  const load = useCallback(() => {
    const params = { page, limit: 25 };
    if (search.trim()) params.search = search.trim();
    if (category !== "all") params.category_id = category;
    if (status !== "all") params.status = status;
    api.get("/kb/articles", { params }).then((r) => setData(r.data)).catch(() => {});
  }, [page, search, category, status]);
  useEffect(() => { load(); }, [load]);

  const canCreate = MANAGER_ROLES.includes(user.role);

  return (
    <div className="px-8 py-8" data-testid="knowledge-base-page">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="font-heading text-3xl font-medium tracking-tight">Knowledge Base</h1>
          <p className="mt-1 text-sm text-zinc-500">
            What the AI receptionist knows. Only <span className="text-emerald-400">approved</span> + AI-readable articles are ever used on calls.
          </p>
        </div>
        {canCreate && (
          <button data-testid="kb-new-article-button" onClick={() => navigate("/knowledge-base/new")}
            className="flex h-9 items-center gap-2 rounded-md bg-emerald-500 px-4 text-sm font-medium text-zinc-950 transition-colors duration-150 hover:bg-emerald-400">
            <Plus size={15} weight="bold" /> New article
          </button>
        )}
      </div>

      <div className="mt-6 flex flex-wrap gap-3">
        <div className="relative w-72">
          <MagnifyingGlass size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-zinc-600" />
          <input
            data-testid="kb-search-input"
            className="h-9 w-full rounded-md border border-zinc-800 bg-zinc-900 pl-9 pr-3 text-sm text-zinc-200 focus:border-zinc-400 focus:outline-none"
            placeholder="Search title, body, tags…"
            value={search}
            onChange={(e) => { setSearch(e.target.value); setPage(1); }}
          />
        </div>
        <div className="w-52">
          <Select value={category} onValueChange={(v) => { setCategory(v); setPage(1); }}>
            <SelectTrigger data-testid="kb-filter-category" className={selectCls}><SelectValue /></SelectTrigger>
            <SelectContent className="border-white/10 bg-[#1C1C1F] text-zinc-200">
              <SelectItem value="all">All categories</SelectItem>
              {categories.map((c) => <SelectItem key={c.id} value={c.id}>{c.name}</SelectItem>)}
            </SelectContent>
          </Select>
        </div>
        <div className="w-48">
          <Select value={status} onValueChange={(v) => { setStatus(v); setPage(1); }}>
            <SelectTrigger data-testid="kb-filter-status" className={selectCls}><SelectValue /></SelectTrigger>
            <SelectContent className="border-white/10 bg-[#1C1C1F] text-zinc-200">
              <SelectItem value="all">All statuses</SelectItem>
              {STATUSES.map((s) => <SelectItem key={s} value={s}>{s.replace(/_/g, " ")}</SelectItem>)}
            </SelectContent>
          </Select>
        </div>
      </div>

      <div className="mt-4 overflow-x-auto rounded-md border border-white/10 bg-[#141416]" data-testid="kb-articles-table">
        <table className="w-full min-w-[860px] text-sm">
          <thead>
            <tr className="border-b border-white/10">
              <th className={thCls}>Title</th><th className={thCls}>Category</th><th className={thCls}>Status</th>
              <th className={thCls}>Version</th><th className={thCls}>AI</th><th className={thCls}>Updated</th>
            </tr>
          </thead>
          <tbody>
            {data.items.length === 0 ? (
              <tr><td colSpan={6} className="px-4 py-10 text-center font-mono-data text-[10px] uppercase tracking-[0.15em] text-zinc-600">// no articles match</td></tr>
            ) : data.items.map((a) => (
              <tr key={a.id} data-testid={`kb-row-${a.id}`} onClick={() => navigate(`/knowledge-base/${a.id}`)}
                className="cursor-pointer border-b border-white/5 transition-colors duration-150 hover:bg-white/5">
                <td className="px-4 py-3">
                  <p className="text-zinc-200">{a.title}</p>
                  {a.tags?.length > 0 && (
                    <p className="mt-0.5 font-mono-data text-[9px] uppercase tracking-[0.1em] text-zinc-600">
                      {a.tags.slice(0, 5).map((t) => `#${t}`).join("  ")}
                    </p>
                  )}
                </td>
                <td className="px-4 py-3 text-zinc-400">{a.category_name || "—"}</td>
                <td className="px-4 py-3"><KbStatusBadge value={a.status} /></td>
                <td className="px-4 py-3 font-mono-data text-xs text-zinc-500">v{a.version}</td>
                <td className="px-4 py-3">
                  {a.ai_readable ? <Robot size={14} className="text-emerald-400" /> : <span className="text-zinc-700">—</span>}
                </td>
                <td className="px-4 py-3 font-mono-data text-[10px] text-zinc-500">{new Date(a.updated_at).toLocaleDateString("en-AU", { day: "numeric", month: "short", year: "numeric" })}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <div className="flex items-center justify-between border-t border-white/10 px-4 py-2.5">
          <p className="font-mono-data text-[10px] text-zinc-600">{data.total} articles · page {data.page} of {data.pages}</p>
          <div className="flex gap-2">
            <button data-testid="kb-prev" disabled={page <= 1} onClick={() => setPage(page - 1)}
              className="h-7 rounded-md border border-white/10 px-3 text-xs text-zinc-300 transition-colors duration-150 hover:bg-white/5 disabled:opacity-40">Prev</button>
            <button data-testid="kb-next" disabled={page >= data.pages} onClick={() => setPage(page + 1)}
              className="h-7 rounded-md border border-white/10 px-3 text-xs text-zinc-300 transition-colors duration-150 hover:bg-white/5 disabled:opacity-40">Next</button>
          </div>
        </div>
      </div>
    </div>
  );
}
