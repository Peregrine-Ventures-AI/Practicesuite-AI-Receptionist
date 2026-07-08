import { useState } from "react";
import { NavLink, Outlet, useNavigate } from "react-router-dom";
import {
  SquaresFour, PhoneCall, CheckSquare, CalendarCheck, CalendarBlank,
  AddressBook, BookOpen, ListChecks, PhoneOutgoing, WhatsappLogo,
  ChartBar, PlugsConnected, Gear, ClockCounterClockwise,
  SignOut, CaretDown, Waveform, List, X,
} from "@phosphor-icons/react";
import { useAuth, ADMIN_ROLES, ROLE_LABELS } from "../context/AuthContext";
import { NotificationsBell } from "./NotificationsBell";
import { GlobalSearch } from "./GlobalSearch";
import {
  DropdownMenu, DropdownMenuContent, DropdownMenuItem,
  DropdownMenuLabel, DropdownMenuSeparator, DropdownMenuTrigger,
} from "./ui/dropdown-menu";

const NAV_ITEMS = [
  { label: "Dashboard", path: "/", icon: SquaresFour, end: true },
  { label: "Calls", path: "/calls", icon: PhoneCall },
  { label: "Tasks", path: "/tasks", icon: CheckSquare },
  { label: "Appointments", path: "/appointments", icon: CalendarCheck },
  { label: "Calendar", path: "/calendar", icon: CalendarBlank },
  { label: "Contacts", path: "/contacts", icon: AddressBook },
  { label: "Knowledge Base", path: "/knowledge-base", icon: BookOpen },
  { label: "Scripts & Rules", path: "/scripts", icon: ListChecks },
  { label: "Outbound", path: "/outbound", icon: PhoneOutgoing },
  { label: "WhatsApp", path: "/whatsapp", icon: WhatsappLogo },
  { label: "Reports", path: "/reports", icon: ChartBar },
  { label: "Integrations", path: "/integrations", icon: PlugsConnected, roles: ADMIN_ROLES },
  { label: "Settings", path: "/settings", icon: Gear, roles: ADMIN_ROLES },
  { label: "Audit Logs", path: "/audit-logs", icon: ClockCounterClockwise, roles: ADMIN_ROLES },
];

export const AppShell = () => {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const [mobileNavOpen, setMobileNavOpen] = useState(false);

  const visibleItems = NAV_ITEMS.filter(
    (item) => !item.roles || item.roles.includes(user.role)
  );

  const handleLogout = async () => {
    await logout();
    navigate("/login");
  };

  return (
    <div className="min-h-screen bg-[#0A0A0B] text-zinc-50 lg:grid lg:grid-cols-[240px_1fr]">
      {/* Mobile backdrop */}
      {mobileNavOpen && (
        <div className="fixed inset-0 z-40 bg-black/60 lg:hidden" data-testid="mobile-nav-backdrop"
          onClick={() => setMobileNavOpen(false)} />
      )}
      {/* Sidebar */}
      <aside
        className={`fixed inset-y-0 left-0 z-50 flex h-screen w-60 flex-col border-r border-white/10 bg-[#0E0E11] transition-transform duration-200 lg:sticky lg:top-0 lg:translate-x-0 ${
          mobileNavOpen ? "translate-x-0" : "-translate-x-full"
        }`}
        data-testid="app-sidebar"
      >
        <div className="flex h-16 items-center gap-2.5 border-b border-white/10 px-5">
          <Waveform size={22} weight="bold" className="text-emerald-400" />
          <div>
            <p className="font-heading text-sm font-semibold tracking-tight leading-none">Practice Suite</p>
            <p className="mt-1 font-mono-data text-[10px] uppercase tracking-[0.15em] text-zinc-500">AI Receptionist</p>
          </div>
          <button data-testid="mobile-nav-close" onClick={() => setMobileNavOpen(false)}
            className="ml-auto text-zinc-500 transition-colors duration-150 hover:text-white lg:hidden">
            <X size={16} />
          </button>
        </div>
        <nav className="flex-1 overflow-y-auto py-3">
          {visibleItems.map((item) => {
            const Icon = item.icon;
            const testId = `nav-${item.label.toLowerCase().replace(/[^a-z0-9]+/g, "-")}`;
            return (
              <NavLink
                key={item.path}
                to={item.path}
                end={item.end}
                data-testid={testId}
                onClick={() => setMobileNavOpen(false)}
                className={({ isActive }) =>
                  `flex items-center gap-3 border-l-2 px-5 py-2 text-sm transition-colors duration-150 ${
                    isActive
                      ? "border-white bg-white/5 text-white"
                      : "border-transparent text-zinc-400 hover:bg-white/5 hover:text-white"
                  }`
                }
              >
                <Icon size={17} />
                {item.label}
              </NavLink>
            );
          })}
        </nav>
        <div className="border-t border-white/10 px-5 py-3">
          <p className="font-mono-data text-[10px] uppercase tracking-[0.15em] text-zinc-600">KV Tax & Accounting</p>
        </div>
      </aside>

      {/* Main */}
      <div className="flex min-w-0 flex-col">
        {/* Topbar */}
        <header className="sticky top-0 z-40 flex h-16 items-center justify-between gap-3 border-b border-white/10 bg-[#0A0A0B] px-4 lg:px-6" data-testid="app-topbar">
          <div className="flex min-w-0 items-center gap-3">
            <button data-testid="mobile-nav-toggle" onClick={() => setMobileNavOpen(true)}
              className="text-zinc-400 transition-colors duration-150 hover:text-white lg:hidden">
              <List size={20} />
            </button>
            <GlobalSearch />
          </div>
          <div className="flex items-center gap-2">
            <NotificationsBell />
            <DropdownMenu>
            <DropdownMenuTrigger asChild>
              <button
                data-testid="user-menu-trigger"
                className="flex items-center gap-3 rounded-md px-2 py-1.5 transition-colors duration-150 hover:bg-white/5 focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-white"
              >
                <div className="flex h-8 w-8 items-center justify-center rounded-md border border-white/20 bg-white/5 font-mono-data text-xs font-medium">
                  {user.name.split(" ").map((n) => n[0]).slice(0, 2).join("")}
                </div>
                <div className="text-left">
                  <p className="text-sm leading-none">{user.name}</p>
                  <p className="mt-1 font-mono-data text-[10px] uppercase tracking-[0.1em] text-zinc-500" data-testid="user-role-badge">
                    {ROLE_LABELS[user.role]}
                  </p>
                </div>
                <CaretDown size={12} className="text-zinc-500" />
              </button>
            </DropdownMenuTrigger>
            <DropdownMenuContent align="end" className="w-56 border-white/10 bg-[#141416] text-zinc-200">
              <DropdownMenuLabel className="font-normal">
                <p className="text-sm">{user.name}</p>
                <p className="text-xs text-zinc-500">{user.email}</p>
              </DropdownMenuLabel>
              <DropdownMenuSeparator className="bg-white/10" />
              <DropdownMenuItem
                data-testid="logout-button"
                onClick={handleLogout}
                className="cursor-pointer focus:bg-white/5 focus:text-white"
              >
                <SignOut size={15} className="mr-2" /> Log out
              </DropdownMenuItem>
            </DropdownMenuContent>
          </DropdownMenu>
          </div>
        </header>

        <main className="min-w-0 flex-1 animate-in fade-in duration-300">
          <Outlet />
        </main>
      </div>
    </div>
  );
};
