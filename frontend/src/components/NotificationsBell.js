import { useCallback, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Bell, Checks } from "@phosphor-icons/react";
import api from "../lib/api";
import {
  DropdownMenu, DropdownMenuContent, DropdownMenuTrigger,
} from "./ui/dropdown-menu";

const POLL_MS = 30000;

export const NotificationsBell = () => {
  const navigate = useNavigate();
  const [data, setData] = useState({ items: [], unread_count: 0 });

  const load = useCallback(() => {
    api.get("/notifications", { params: { limit: 15 } }).then((r) => setData(r.data)).catch(() => {});
  }, []);

  useEffect(() => {
    load();
    const t = setInterval(load, POLL_MS);
    return () => clearInterval(t);
  }, [load]);

  const openItem = async (n) => {
    if (!n.read) {
      try { await api.post(`/notifications/${n.id}/read`); } catch (e) { /* noop */ }
    }
    load();
    if (n.entity_type === "call" && n.entity_id) navigate(`/calls/${n.entity_id}`);
    else if (n.entity_type === "task") navigate("/tasks");
  };

  const markAll = async () => {
    await api.post("/notifications/read-all");
    load();
  };

  return (
    <DropdownMenu onOpenChange={(open) => open && load()}>
      <DropdownMenuTrigger asChild>
        <button
          data-testid="notifications-bell"
          className="relative flex h-9 w-9 items-center justify-center rounded-md transition-colors duration-150 hover:bg-white/5 focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-white"
        >
          <Bell size={18} className="text-zinc-400" />
          {data.unread_count > 0 && (
            <span
              data-testid="notifications-unread-count"
              className="absolute -right-0.5 -top-0.5 flex h-4 min-w-4 items-center justify-center rounded-full bg-red-500 px-1 font-mono-data text-[9px] font-medium text-white"
            >
              {data.unread_count > 9 ? "9+" : data.unread_count}
            </span>
          )}
        </button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-96 border-white/10 bg-[#141416] p-0 text-zinc-200">
        <div className="flex items-center justify-between border-b border-white/10 px-4 py-2.5">
          <p className="font-mono-data text-[10px] uppercase tracking-[0.15em] text-zinc-500">Notifications</p>
          <button
            data-testid="notifications-mark-all-read"
            onClick={markAll}
            className="flex items-center gap-1 text-[11px] text-zinc-400 transition-colors duration-150 hover:text-white"
          >
            <Checks size={13} /> Mark all read
          </button>
        </div>
        <div className="max-h-96 overflow-y-auto" data-testid="notifications-list">
          {data.items.length === 0 ? (
            <p className="px-4 py-8 text-center text-xs text-zinc-600">No notifications yet.</p>
          ) : (
            data.items.map((n) => (
              <button
                key={n.id}
                data-testid={`notification-item-${n.id}`}
                onClick={() => openItem(n)}
                className={`block w-full border-b border-white/5 px-4 py-3 text-left transition-colors duration-150 hover:bg-white/5 ${
                  n.read ? "opacity-50" : ""
                }`}
              >
                <div className="flex items-center gap-2">
                  {!n.read && <span className="h-1.5 w-1.5 shrink-0 rounded-full bg-emerald-400" />}
                  <p className="truncate text-sm text-zinc-200">{n.title}</p>
                </div>
                <p className="mt-0.5 line-clamp-2 text-xs text-zinc-500">{n.body}</p>
                <p className="mt-1 font-mono-data text-[9px] uppercase tracking-[0.1em] text-zinc-600">
                  {n.type.replace(/_/g, " ")} · {new Date(n.created_at).toLocaleString("en-AU", { dateStyle: "short", timeStyle: "short" })}
                </p>
              </button>
            ))
          )}
        </div>
      </DropdownMenuContent>
    </DropdownMenu>
  );
};
