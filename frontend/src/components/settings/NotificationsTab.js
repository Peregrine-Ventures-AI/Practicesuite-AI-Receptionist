import { useEffect, useState } from "react";
import { toast } from "sonner";
import api, { formatApiError } from "../../lib/api";
import { Switch } from "../ui/switch";
import { Chip } from "../CallBadges";
import { cardCls } from "./ProfileTab";

const CHANNELS = [
  ["in_app", "In-app notifications", "Live — the bell in the top bar.", true],
  ["email", "Email", "Placeholder — no email provider connected yet.", false],
  ["sms", "SMS", "Placeholder — no SMS provider connected yet.", false],
  ["whatsapp", "WhatsApp", "Placeholder — WhatsApp Business API not connected (inbox is simulated).", false],
];

export const NotificationsTab = () => {
  const [prefs, setPrefs] = useState(null);

  useEffect(() => {
    api.get("/settings/notifications").then((r) => setPrefs(r.data)).catch(() => {});
  }, []);

  if (!prefs) return <p className="font-mono-data text-[10px] uppercase tracking-[0.15em] text-zinc-600">// loading</p>;

  const toggle = async (key, value) => {
    const next = { ...prefs, [key]: value };
    setPrefs(next);
    try {
      const { data } = await api.put("/settings/notifications", next);
      setPrefs(data);
      toast.success("Preferences saved");
    } catch (err) {
      setPrefs(prefs);
      toast.error(formatApiError(err.response?.data?.detail) || "Save failed");
    }
  };

  return (
    <div className={cardCls} data-testid="settings-notifications-tab">
      <p className="text-sm text-zinc-400">Your personal notification channels.</p>
      <div className="mt-4 space-y-3">
        {CHANNELS.map(([key, label, note, live]) => (
          <div key={key} className="flex items-center justify-between rounded-md border border-white/10 bg-[#101012] px-4 py-3">
            <div>
              <p className="flex items-center gap-2 text-sm text-zinc-200">
                {label} {live ? <Chip tone="emerald">live</Chip> : <Chip tone="amber">placeholder</Chip>}
              </p>
              <p className="mt-0.5 text-[11px] text-zinc-600">{note}</p>
            </div>
            <Switch data-testid={`notif-${key}-toggle`} checked={prefs[key]} disabled={key === "in_app"}
              onCheckedChange={(c) => toggle(key, c)} className="data-[state=checked]:bg-emerald-500" />
          </div>
        ))}
      </div>
    </div>
  );
};
