import { Tabs, TabsContent, TabsList, TabsTrigger } from "../components/ui/tabs";
import { ProfileTab } from "../components/settings/ProfileTab";
import { AiTab } from "../components/settings/AiTab";
import { RoutingTab } from "../components/settings/RoutingTab";
import { AvailabilityTab } from "../components/settings/AvailabilityTab";
import { UsersTab } from "../components/settings/UsersTab";
import { NotificationsTab } from "../components/settings/NotificationsTab";
import { ComplianceTab } from "../components/settings/ComplianceTab";

const TABS = [
  ["profile", "Practice Profile", ProfileTab],
  ["ai", "AI Receptionist", AiTab],
  ["routing", "Call Routing", RoutingTab],
  ["availability", "Staff Availability", AvailabilityTab],
  ["users", "Users", UsersTab],
  ["notifications", "Notifications", NotificationsTab],
  ["compliance", "Data & Compliance", ComplianceTab],
];

export default function SettingsPage() {
  return (
    <div className="px-8 py-8" data-testid="settings-page">
      <h1 className="font-heading text-3xl font-medium tracking-tight">Settings</h1>
      <p className="mt-1 text-sm text-zinc-500">Practice configuration, AI behaviour, routing and compliance.</p>

      <Tabs defaultValue="profile" className="mt-6">
        <TabsList className="h-auto flex-wrap justify-start gap-1 rounded-md border border-white/10 bg-[#0E0E11] p-1">
          {TABS.map(([value, label]) => (
            <TabsTrigger key={value} value={value} data-testid={`settings-tab-${value}`}
              className="rounded px-3 py-1.5 text-xs text-zinc-400 data-[state=active]:bg-white/10 data-[state=active]:text-white">
              {label}
            </TabsTrigger>
          ))}
        </TabsList>
        {TABS.map(([value, , Component]) => (
          <TabsContent key={value} value={value} className="mt-6 max-w-4xl">
            <Component />
          </TabsContent>
        ))}
      </Tabs>
    </div>
  );
}
