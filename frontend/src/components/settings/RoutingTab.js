import { useEffect, useState } from "react";
import { toast } from "sonner";
import api, { formatApiError } from "../../lib/api";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "../ui/select";
import { cardCls, saveBtnCls } from "./ProfileTab";

const ROLE_TARGETS = [
  ["reception_manager", "Reception Manager (role)"],
  ["practice_admin", "Practice Admin (role)"],
  ["accountant", "Accountant (role — prefers the client's own accountant)"],
  ["staff", "Staff (role)"],
];

export const RoutingTab = () => {
  const [routing, setRouting] = useState(null);
  const [users, setUsers] = useState([]);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    api.get("/settings/routing").then((r) => setRouting(r.data.routing)).catch(() => {});
    api.get("/users").then((r) => setUsers(r.data.filter((u) => u.role !== "super_admin"))).catch(() => {});
  }, []);

  if (!routing) return <p className="font-mono-data text-[10px] uppercase tracking-[0.15em] text-zinc-600">// loading</p>;

  const save = async () => {
    setSaving(true);
    try {
      const { data } = await api.put("/settings/routing", { routing });
      setRouting(data.routing);
      toast.success("Routing saved — new tasks route accordingly");
    } catch (err) {
      toast.error(formatApiError(err.response?.data?.detail) || "Save failed");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="space-y-5" data-testid="settings-routing-tab">
      <div className={cardCls}>
        <p className="text-sm text-zinc-400">
          Where the AI routes auto-created tasks: each call action type goes to a <span className="text-zinc-200">role</span> or a{" "}
          <span className="text-zinc-200">specific staff member</span>.
        </p>
        <div className="mt-4 space-y-2.5">
          {Object.keys(routing).map((action) => (
            <div key={action} className="flex items-center gap-4">
              <span className="w-56 font-mono-data text-[11px] uppercase tracking-[0.08em] text-zinc-400">
                {action.replace(/_/g, " ")}
              </span>
              <div className="w-80">
                <Select value={routing[action]} onValueChange={(v) => setRouting((r) => ({ ...r, [action]: v }))}>
                  <SelectTrigger data-testid={`routing-${action}-select`}
                    className="h-8 border-zinc-800 bg-zinc-900 text-xs text-zinc-200 focus:ring-0">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent className="max-h-64 border-white/10 bg-[#1C1C1F] text-zinc-200">
                    {ROLE_TARGETS.map(([v, l]) => <SelectItem key={v} value={v}>{l}</SelectItem>)}
                    {users.map((u) => <SelectItem key={u.id} value={u.id}>{u.name} (specific)</SelectItem>)}
                  </SelectContent>
                </Select>
              </div>
            </div>
          ))}
        </div>
      </div>
      <button data-testid="routing-save-button" onClick={save} disabled={saving} className={saveBtnCls}>
        {saving ? "Saving…" : "Save routing"}
      </button>
    </div>
  );
};
