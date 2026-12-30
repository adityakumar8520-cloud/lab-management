// Fixed high-contrast deep-navy, white, and teal SaaS shell for authorized staff.

import { useState, type ReactNode } from "react";
import { NavLink } from "react-router-dom";
import {
  BarChart3,
  ClipboardCheck,
  CreditCard,
  FileText,
  FlaskConical,
  LayoutDashboard,
  LogOut,
  Menu,
  Settings,
  TestTube2,
  UserCog,
  UserPlus,
  Users,
  X,
  type LucideIcon,
} from "lucide-react";
import { useAuth } from "../context/AuthContext";
import type { StaffRole } from "../types";

interface MenuItem {
  label: string;
  to: string;
  icon: LucideIcon;
  ready: boolean;
  allowedRoles?: StaffRole[];
}

const MENU_ITEMS: MenuItem[] = [
  { label: "Dashboard", to: "/", icon: LayoutDashboard, ready: true },
  { label: "Patients", to: "/patients", icon: Users, ready: true },
  {
    label: "Registration",
    to: "/registration",
    icon: UserPlus,
    ready: true,
    allowedRoles: ["administrator", "receptionist", "technician"],
  },
  { label: "Test Management", to: "/tests", icon: FlaskConical, ready: true },
  { label: "Sample Management", to: "/samples", icon: TestTube2, ready: true },
  { label: "Result Entry", to: "/results", icon: ClipboardCheck, ready: true },
  { label: "Reports", to: "/reports", icon: FileText, ready: true },
  { label: "Billing", to: "/billing", icon: CreditCard, ready: true },
  { label: "Analytics", to: "/analytics", icon: BarChart3, ready: false },
  {
    label: "Staff Management",
    to: "/staff",
    icon: UserCog,
    ready: true,
    allowedRoles: ["administrator"],
  },
  {
    label: "Settings",
    to: "/settings",
    icon: Settings,
    ready: true,
  },
];

interface LayoutProps {
  title: string;
  subtitle?: string;
  actions?: ReactNode;
  children: ReactNode;
}

export default function Layout({ title, subtitle, actions, children }: LayoutProps) {
  const [mobileOpen, setMobileOpen] = useState(false);
  const { user, logout } = useAuth();

  const visibleItems = MENU_ITEMS.filter(
    (item) => !item.allowedRoles || (user && item.allowedRoles.includes(user.role))
  );

  const sidebarContent = (
    <div className="flex h-full flex-col bg-navy-950 text-white">
      <div className="flex items-center justify-between border-b border-navy-800 px-5 py-4">
        <div>
          <div className="text-base font-bold tracking-tight text-white">LabPulse LIMS</div>
          <div className="text-[11px] font-medium uppercase tracking-wider text-teal-300">
            Diagnostic Operations
          </div>
        </div>
        <button
          type="button"
          onClick={() => setMobileOpen(false)}
          className="rounded-md p-1 text-slate-200 hover:bg-navy-800 lg:hidden"
          aria-label="Close navigation"
        >
          <X className="h-5 w-5" />
        </button>
      </div>

      <nav className="flex-1 space-y-1 overflow-y-auto px-3 py-4">
        {visibleItems.map((item) => {
          const Icon = item.icon;
          return (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.to === "/"}
              onClick={() => setMobileOpen(false)}
              className={({ isActive }) =>
                [
                  "flex items-center justify-between rounded-lg border-l-4 px-3 py-2.5 text-sm font-medium transition-colors",
                  isActive
                    ? "border-teal-400 bg-navy-800 text-white"
                    : item.ready
                      ? "border-transparent text-slate-100 hover:bg-navy-800/80 hover:text-white"
                      : "border-transparent text-slate-300 hover:bg-navy-800/60 hover:text-white",
                ].join(" ")
              }
            >
              <span className="flex items-center gap-3">
                <Icon className="h-4 w-4 shrink-0 text-teal-300" />
                <span>{item.label}</span>
              </span>
              {!item.ready && (
                <span className="rounded bg-navy-800 px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-slate-300">
                  Soon
                </span>
              )}
            </NavLink>
          );
        })}
      </nav>

      <div className="border-t border-navy-800 bg-navy-900/80 px-4 py-3.5">
        {user && (
          <div className="flex items-center justify-between gap-2">
            <div className="min-w-0">
              <div className="truncate text-sm font-semibold text-white">{user.full_name}</div>
              <div className="text-[11px] font-medium uppercase tracking-wide text-teal-300">
                {user.role} · {user.staff_code}
              </div>
            </div>
            <button
              type="button"
              onClick={logout}
              title="Sign out"
              className="inline-flex items-center gap-1 rounded-md border border-navy-700 bg-navy-800 px-2.5 py-1.5 text-xs font-medium text-slate-100 hover:bg-navy-700"
            >
              <LogOut className="h-3.5 w-3.5" />
              <span>Exit</span>
            </button>
          </div>
        )}
      </div>
    </div>
  );

  return (
    <div className="min-h-screen bg-slate-50">
      <aside className="fixed inset-y-0 left-0 z-30 hidden w-64 border-r border-navy-800 lg:block">
        {sidebarContent}
      </aside>

      {mobileOpen && (
        <div className="fixed inset-0 z-40 flex lg:hidden">
          <div
            className="fixed inset-0 bg-slate-950/60"
            onClick={() => setMobileOpen(false)}
          />
          <aside className="relative z-50 w-64 max-w-full">{sidebarContent}</aside>
        </div>
      )}

      <div className="lg:pl-64">
        <header className="sticky top-0 z-20 border-b border-slate-200 bg-white">
          <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-4 px-4 py-4 sm:px-6 lg:px-8">
            <div className="flex items-center gap-3">
              <button
                type="button"
                onClick={() => setMobileOpen(true)}
                className="rounded-lg border border-slate-300 p-2 text-slate-700 hover:bg-slate-100 lg:hidden"
                aria-label="Open navigation"
              >
                <Menu className="h-5 w-5" />
              </button>
              <div>
                <h1 className="text-xl font-bold tracking-tight text-navy-900 sm:text-2xl">
                  {title}
                </h1>
                {subtitle && <p className="text-sm text-slate-600">{subtitle}</p>}
              </div>
            </div>
            {actions && <div className="flex items-center gap-2.5">{actions}</div>}
          </div>
        </header>

        <main className="mx-auto max-w-7xl px-4 py-6 sm:px-6 lg:px-8">{children}</main>
      </div>
    </div>
  );
}
