import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { MagnifyingGlass, AddressBook, PhoneCall, CheckSquare } from "@phosphor-icons/react";
import api from "../lib/api";

const GROUPS = [
  ["contacts", "Contacts", AddressBook],
  ["calls", "Calls", PhoneCall],
  ["tasks", "Tasks", CheckSquare],
];

export const GlobalSearch = () => {
  const navigate = useNavigate();
  const [q, setQ] = useState("");
  const [results, setResults] = useState(null);
  const [open, setOpen] = useState(false);
  const boxRef = useRef(null);

  useEffect(() => {
    if (q.trim().length < 2) { setResults(null); setOpen(false); return; }
    const t = setTimeout(() => {
      api.get("/search", { params: { q: q.trim() } })
        .then((r) => { setResults(r.data); setOpen(true); })
        .catch(() => {});
    }, 300);
    return () => clearTimeout(t);
  }, [q]);

  useEffect(() => {
    const onClick = (e) => { if (boxRef.current && !boxRef.current.contains(e.target)) setOpen(false); };
    document.addEventListener("mousedown", onClick);
    return () => document.removeEventListener("mousedown", onClick);
  }, []);

  const go = (path) => { setOpen(false); setQ(""); navigate(path); };

  const label = (group, item) => {
    if (group === "contacts") return { title: item.name, sub: item.mobile || item.phone || item.contact_type, path: `/contacts/${item.id}` };
    if (group === "calls") return { title: item.caller_name || item.caller_phone || "Unknown caller", sub: (item.summary || "").slice(0, 60), path: `/calls/${item.id}` };
    return { title: item.title, sub: `${item.status.replace(/_/g, " ")} · ${item.priority}`, path: `/tasks?search=${encodeURIComponent(item.title)}` };
  };

  const total = results ? GROUPS.reduce((n, [k]) => n + results[k].length, 0) : 0;

  return (
    <div className="relative w-80" ref={boxRef}>
      <MagnifyingGlass size={15} className="absolute left-3 top-1/2 -translate-y-1/2 text-zinc-500" />
      <input
        data-testid="global-search-input"
        placeholder="Search contacts, calls, tasks…"
        value={q}
        onChange={(e) => setQ(e.target.value)}
        onFocus={() => { if (results) setOpen(true); }}
        onKeyDown={(e) => { if (e.key === "Escape") setOpen(false); }}
        className="h-9 w-full rounded-md border border-zinc-800 bg-zinc-900 pl-9 pr-3 text-sm text-zinc-300 placeholder:text-zinc-600 focus:border-zinc-400 focus:outline-none"
      />
      {open && results && (
        <div data-testid="global-search-results"
          className="absolute left-0 top-11 z-50 w-[26rem] rounded-md border border-white/10 bg-[#141416] py-2 shadow-2xl">
          {total === 0 ? (
            <p className="px-4 py-3 text-xs text-zinc-500" data-testid="global-search-empty">No matches for “{q}”.</p>
          ) : (
            GROUPS.map(([key, groupLabel, Icon]) =>
              results[key].length === 0 ? null : (
                <div key={key}>
                  <p className="px-4 pb-1 pt-2 font-mono-data text-[9px] uppercase tracking-[0.18em] text-zinc-600">{groupLabel}</p>
                  {results[key].map((item) => {
                    const { title, sub, path } = label(key, item);
                    return (
                      <button key={item.id} data-testid={`search-result-${key}-${item.id}`} onClick={() => go(path)}
                        className="flex w-full items-center gap-3 px-4 py-2 text-left transition-colors duration-150 hover:bg-white/5">
                        <Icon size={14} className="shrink-0 text-zinc-500" />
                        <span className="min-w-0">
                          <span className="block truncate text-sm text-zinc-200">{title}</span>
                          <span className="block truncate text-[11px] text-zinc-500">{sub}</span>
                        </span>
                      </button>
                    );
                  })}
                </div>
              ))
          )}
        </div>
      )}
    </div>
  );
};
