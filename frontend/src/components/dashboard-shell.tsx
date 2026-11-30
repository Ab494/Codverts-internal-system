"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import type { LucideIcon } from "lucide-react";
import {
  Briefcase,
  Building2,
  Calendar,
  CalendarDays,
  ChevronDown,
  FileText,
  Clock,
  History,
  Layers,
  Settings,
  Boxes,
  FolderKanban,
  LayoutDashboard,
  ListChecks,
  LogOut,
  Menu,
  Receipt,
  ScrollText,
  ShieldCheck,
  ShoppingCart,
  UserCog,
  Users,
  X,
} from "lucide-react";
import { fetchOperatorAccess, operatorAccessKey } from "@/lib/account-management-api";
import { fetchMe, logout } from "@/lib/auth";
import { initials } from "@/lib/format";
import { fetchMyContext } from "@/lib/self-service-api";
import { cn } from "@/lib/cn";
import { NotificationBell } from "@/components/notification-bell";

interface NavItem {
  label: string;
  href: string;
  module: string;
  permissions?: string[];
  contextFlag?: "has_profile" | "is_manager";
  icon: LucideIcon;
  section?: string;
  group?: string;
  requiresAccountManagement?: boolean;
  exact?: boolean;
  prefix?: string;
}

const EMPLOYEE_LIFECYCLE_GROUP = "Onboarding and Offboarding";

const NAV_ITEMS: NavItem[] = [
  { label: "Dashboard", href: "/dashboard", module: "", icon: LayoutDashboard, exact: true },
  {
    label: "My details", href: "/dashboard/my-space", module: "", icon: UserCog,
    contextFlag: "has_profile", section: "My space", exact: true,
  },
  {
    label: "Leave", href: "/dashboard/my-space/time-off", module: "", icon: Calendar,
    contextFlag: "has_profile", section: "My space",
  },
  {
    label: "Documents", href: "/dashboard/my-space/documents", module: "", icon: FileText,
    contextFlag: "has_profile", section: "My space",
  },
  { label: "My team", href: "/dashboard/my-team", module: "", icon: Users, contextFlag: "is_manager" },
  { label: "Clients", href: "/dashboard/clients", module: "clients", icon: Building2 },
  { label: "Sales Orders", href: "/dashboard/sales-orders", module: "sales", icon: ShoppingCart },
  {
    label: "Systems",
    href: "/dashboard/projects",
    module: "projects",
    icon: Boxes,
    section: "Delivery",
  },
  {
    label: "Tasks",
    href: "/dashboard/tasks",
    module: "tasks",
    icon: ListChecks,
    section: "Delivery",
  },
  {
    label: "Account Management", href: "/dashboard/account-management", module: "",
    icon: ShieldCheck, section: "Delivery", requiresAccountManagement: true,
  },
  {
    label: "All Meetings",
    href: "/dashboard/meetings",
    module: "meetings",
    icon: CalendarDays,
    section: "Meetings",
    exact: true,
    prefix: "/dashboard/meetings",
  },
  { label: "Calendar", href: "/dashboard/meetings/calendar", module: "meetings", icon: Calendar, section: "Meetings" },
  { label: "Upcoming", href: "/dashboard/meetings/upcoming", module: "meetings", icon: Clock, section: "Meetings" },
  { label: "Today's Meetings", href: "/dashboard/meetings/today", module: "meetings", icon: CalendarDays, section: "Meetings" },
  { label: "Past Meetings", href: "/dashboard/meetings/past", module: "meetings", icon: History, section: "Meetings" },
  { label: "My Meetings", href: "/dashboard/meetings/mine", module: "meetings", icon: Users, section: "Meetings" },
  { label: "Meeting Minutes", href: "/dashboard/meetings/minutes", module: "meetings", icon: ScrollText, section: "Meetings" },
  { label: "Action Items", href: "/dashboard/meetings/action-items", module: "meetings", icon: ListChecks, section: "Meetings" },
  { label: "Reports", href: "/dashboard/meetings/reports", module: "meetings", icon: FileText, section: "Meetings" },
  { label: "Invoices", href: "/dashboard/invoices", module: "finance", icon: Receipt },
  { label: "Team", href: "/dashboard/team", module: "team", icon: Users },
  {
    label: "People", href: "/dashboard/people", module: "people", icon: UserCog,
    permissions: ["people.view_records", "people.hire"],
    section: "HR",
  },
  {
    label: "Time off", href: "/dashboard/hr/time-off", module: "people", icon: Calendar,
    permissions: ["people.approve_time_off"], section: "HR", exact: true,
  },
  {
    label: "Leave policies", href: "/dashboard/hr/time-off/policies", module: "people", icon: Settings,
    permissions: ["people.manage_leave_policy"], section: "HR",
  },
  {
    label: "Attendance", href: "/dashboard/hr/attendance", module: "people", icon: Clock,
    permissions: ["people.manage_attendance"], section: "HR",
  },
  {
    label: "Contracts and documents", href: "/dashboard/hr/documents", module: "people", icon: FileText,
    permissions: ["people.view_contracts", "people.manage_contracts", "people.view_documents", "people.manage_documents"],
    section: "HR",
  },
  {
    label: "Recruitment", href: "/dashboard/hr/recruitment", module: "people", icon: Briefcase,
    permissions: ["people.manage_recruitment"], section: "HR",
  },
  {
    label: "Onboarding", href: "/dashboard/hr/onboarding", module: "people", icon: ListChecks,
    permissions: ["people.manage_onboarding"], section: "HR", group: EMPLOYEE_LIFECYCLE_GROUP,
  },
  {
    label: "Offboarding", href: "/dashboard/hr/offboarding", module: "people", icon: LogOut,
    permissions: ["people.manage_offboarding"], section: "HR", group: EMPLOYEE_LIFECYCLE_GROUP,
  },
  {
    label: "Users",
    href: "/dashboard/admin/users",
    module: "administration",
    icon: UserCog,
    section: "Administration",
  },
  {
    label: "Roles",
    href: "/dashboard/admin/roles",
    module: "administration",
    icon: ShieldCheck,
    section: "Administration",
  },
  {
    label: "Departments",
    href: "/dashboard/admin/departments",
    module: "organization",
    icon: Briefcase,
    section: "Administration",
  },
  {
    label: "Audit Logs",
    href: "/dashboard/admin/audit-logs",
    module: "administration",
    icon: ScrollText,
    section: "Administration",
  },
];

const SECTION_ICONS: Record<string, LucideIcon> = {
  "My space": UserCog,
  Delivery: Layers,
  Administration: Settings,
  Meetings: CalendarDays,
  HR: UserCog,
};

const UPCOMING_HR_AREAS = [
  "Performance reviews",
  "Disciplinary cases",
  "Employee requests",
];

function NavLink({
  item,
  pathname,
  onNavigate,
  nested = false,
}: {
  item: NavItem;
  pathname: string;
  onNavigate: () => void;
  nested?: boolean;
}) {
  const Icon = item.icon;
  const active = item.exact ? pathname === item.href : pathname.startsWith(item.href);
  return (
    <Link
      href={item.href}
      aria-current={active ? "page" : undefined}
      onClick={onNavigate}
      className={cn(
        "relative flex items-center gap-3 rounded-control transition-colors",
        nested ? "px-3 py-1.5 text-[13px]" : "px-3 py-2 text-sm",
        active
          ? "bg-[#12B8D0]/15 font-semibold text-white"
          : "text-white/75 hover:bg-white/10 hover:text-white",
      )}
    >
      {active && (
        <span
          aria-hidden="true"
          className={cn(
            "absolute w-[3px] rounded-full bg-[#12B8D0]",
            nested ? "-left-[0.5625rem] inset-y-1" : "left-0 inset-y-1.5",
          )}
        />
      )}
      <Icon
        className={cn("shrink-0", nested ? "h-3.5 w-3.5" : "h-4 w-4", active ? "text-[#12B8D0]" : "text-white/55")}
        aria-hidden="true"
      />
      {item.label}
    </Link>
  );
}

function SidebarContent({
  items,
  pathname,
  collapsed,
  onToggle,
  onNavigate,
  empty,
}: {
  items: NavItem[];
  pathname: string;
  collapsed: Record<string, boolean>;
  onToggle: (section: string) => void;
  onNavigate: () => void;
  empty: boolean;
}) {
  const [dashboard, ...topItems] = items.filter((item) => !item.section);
  const sections = Array.from(new Set(items.flatMap((item) => item.section ? [item.section] : [])));

  function renderSection(section: string) {
    const isCollapsed = !!collapsed[section];
    const SectionIcon = SECTION_ICONS[section] ?? Layers;
    const sectionItems = items.filter((item) => item.section === section);
    const groups = Array.from(new Set(sectionItems.flatMap((item) => item.group ? [item.group] : [])));
    return (
      <div key={section} className={section === "My space" ? undefined : "pt-4"}>
        <button
          type="button"
          onClick={() => onToggle(section)}
          aria-expanded={!isCollapsed}
          className="flex w-full items-center gap-3 rounded-control px-3 py-2 text-sm text-white/80 transition-colors hover:bg-white/10"
        >
          <SectionIcon className="h-4 w-4 shrink-0 text-white/55" aria-hidden="true" />
          <span className="flex-1 text-left">{section}</span>
          <ChevronDown
            className={cn("h-3.5 w-3.5 text-white/55 transition-transform", isCollapsed && "-rotate-90")}
            aria-hidden="true"
          />
        </button>
        {!isCollapsed && (
          <div className="ml-5 mt-0.5 space-y-0.5 border-l border-white/20 pl-2">
            {sectionItems
              .filter((item) => !item.group)
              .map((item) => (
                <NavLink key={item.href} item={item} pathname={pathname} onNavigate={onNavigate} nested />
              ))}
            {groups.map((group) => {
              const links = sectionItems.filter((item) => item.group === group);
              const isOpen = !collapsed[group];
              return (
                <div key={group}>
                  <button type="button" aria-expanded={isOpen} onClick={() => onToggle(group)}
                    className="flex w-full items-center gap-2 rounded-control px-3 py-1.5 text-left text-[13px] text-white/75 hover:bg-white/10">
                    <ListChecks className="h-3.5 w-3.5 shrink-0 text-white/55" aria-hidden="true" />
                    <span className="flex-1">{group}</span>
                    <ChevronDown className={cn("h-3.5 w-3.5 shrink-0 transition-transform", !isOpen && "-rotate-90")} aria-hidden="true" />
                  </button>
                  {isOpen && (
                    <div className="ml-4 space-y-0.5 border-l border-white/20 pl-2">
                      {links.map((item) => <NavLink key={item.href} item={item} pathname={pathname} onNavigate={onNavigate} nested />)}
                    </div>
                  )}
                </div>
              );
            })}
            {section === "HR" && (
              <div className="px-3 pt-2 text-white/65">
                <p className="text-xs font-medium">Coming soon</p>
                <ul className="mt-1 space-y-1.5 text-[13px]">
                  {UPCOMING_HR_AREAS.map((area) => <li key={area}>{area}</li>)}
                </ul>
              </div>
            )}
          </div>
        )}
      </div>
    );
  }

  return (
    <div className="flex h-full flex-col p-4">
      <nav className="flex-1 space-y-1">
        {dashboard && <NavLink item={dashboard} pathname={pathname} onNavigate={onNavigate} />}
        {sections.includes("My space") && renderSection("My space")}
        {topItems.map((item) => (
          <NavLink key={item.href} item={item} pathname={pathname} onNavigate={onNavigate} />
        ))}
        {sections.filter((section) => section !== "My space").map(renderSection)}

        {empty && (
          <p className="px-3 py-2 text-xs text-muted">
            No sections are available for your role yet.
          </p>
        )}
      </nav>
    </div>
  );
}

export function DashboardShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const [collapsed, setCollapsed] = useState<Record<string, boolean>>({});
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [menuOpen, setMenuOpen] = useState(false);
  const menuRef = useRef<HTMLDivElement>(null);

  const { data: me, isLoading } = useQuery({ queryKey: ["me"], queryFn: fetchMe });
  const { data: myContext } = useQuery({
    queryKey: ["self-service", me?.id, "context"],
    queryFn: ({ signal }) => fetchMyContext(signal),
    enabled: !!me,
  });
  const { data: operatorAccess, isPending: operatorAccessPending, isError: operatorAccessError } = useQuery({
    queryKey: operatorAccessKey(me?.id),
    queryFn: ({ signal }) => fetchOperatorAccess(signal),
    enabled: !!me,
  });
  const hrCollapsed = !NAV_ITEMS.some((item) => item.section === "HR" && pathname.startsWith(item.href));

  const lifecycleCollapsed = !NAV_ITEMS.some((item) =>
    item.group === EMPLOYEE_LIFECYCLE_GROUP && pathname.startsWith(item.href),
  );
  const sectionDefaults: Record<string, boolean> = { HR: hrCollapsed, [EMPLOYEE_LIFECYCLE_GROUP]: lifecycleCollapsed };

  useEffect(() => {
    function onClick(e: MouseEvent) {
      if (menuRef.current && !menuRef.current.contains(e.target as Node)) setMenuOpen(false);
    }
    document.addEventListener("mousedown", onClick);
    return () => document.removeEventListener("mousedown", onClick);
  }, []);

  function toggleSection(section: string) {
    setCollapsed((prev) => ({
      ...prev,
      [section]: !(prev[section] ?? sectionDefaults[section] ?? false),
    }));
  }

  function canOpen(item: NavItem) {
    if (item.requiresAccountManagement) return !!operatorAccess?.has_access;
    if (item.permissions) return !!me && (me.is_superuser || item.permissions.some((code) => me.permissions.includes(code)));
    return !item.module || !!me?.modules.includes(item.module);
  }

  const visibleItems = NAV_ITEMS.filter((item) => canOpen(item) && (!item.contextFlag || myContext?.[item.contextFlag]));
  const currentItem =
    NAV_ITEMS.find((item) => (item.exact ? pathname === item.href : pathname.startsWith(item.href))) ??
    NAV_ITEMS.find((item) => !!item.prefix && pathname.startsWith(item.prefix));
  const denied = !!me && !!currentItem && !canOpen(currentItem) &&
    (!currentItem.requiresAccountManagement || (!operatorAccessPending && !operatorAccessError));

  const crumbs: string[] = [];
  if (currentItem) {
    if (currentItem.section) crumbs.push(currentItem.section);
    crumbs.push(currentItem.label);
    const rest = pathname.slice(currentItem.href.length).split("/").filter(Boolean);
    if (rest.length) crumbs.push(rest[0] === "new" ? "New" : "Details");
  }

  const sidebar = (
    <SidebarContent
      items={visibleItems}
      pathname={pathname}
      collapsed={{ ...sectionDefaults, ...collapsed }}
      onToggle={toggleSection}
      onNavigate={() => setDrawerOpen(false)}
      empty={!isLoading && !!me && visibleItems.length === 0}
    />
  );

  return (
    <div className="flex h-screen overflow-hidden bg-page">

      {/* DESKTOP SIDEBAR: independent from the page scroll */}
      <aside className="hidden h-full w-60 shrink-0 flex-col border-r border-white/10 bg-brand-900 shadow-[2px_0_8px_rgba(7,59,86,0.12)] lg:flex">
        <div className="flex h-14 shrink-0 items-center gap-2 border-b border-white/10 px-4 text-white">
          <div className="flex h-8 w-8 items-center justify-center rounded-control bg-white/15 text-sm font-bold ring-1 ring-white/20">
            C
          </div>
          <span className="text-sm font-semibold">Codverts Ops</span>
        </div>

        <div className="min-h-0 flex-1 overflow-y-auto">
          {sidebar}
        </div>
      </aside>

      {/* MOBILE SIDEBAR */}
      {drawerOpen && (
        <div className="fixed inset-0 z-40 lg:hidden">
          <div
            className="absolute inset-0 bg-black/40"
            onClick={() => setDrawerOpen(false)}
          />
          <aside className="absolute inset-y-0 left-0 flex w-64 flex-col bg-brand-900 text-white shadow-xl">
            <div className="flex h-14 shrink-0 items-center justify-between border-b border-white/10 px-4">
              <div className="flex items-center gap-2">
                <div className="flex h-8 w-8 items-center justify-center rounded-control bg-white/15 text-sm font-bold ring-1 ring-white/20">
                  C
                </div>
                <span className="text-sm font-semibold">Codverts Ops</span>
              </div>
              <button
                type="button"
                onClick={() => setDrawerOpen(false)}
                aria-label="Close menu"
                className="rounded-control p-1.5 text-white/70 hover:bg-white/10 hover:text-white"
              >
                <X className="h-5 w-5" />
              </button>
            </div>
            <div className="min-h-0 flex-1 overflow-y-auto">
              {sidebar}
            </div>
          </aside>
        </div>
      )}

      {/* MAIN BODY: its own independent scroll */}
      <main className="h-full min-w-0 flex-1 overflow-y-auto">
        {/* BODY HEADER: scrolls away with the page */}
        <header className="relative z-30 flex h-14 shrink-0 items-center border-b border-[#064766] bg-[#075B80] text-white shadow-sm">
          <div className="flex min-w-0 flex-1 items-center gap-3 px-4">
            <button
              type="button"
              onClick={() => setDrawerOpen(true)}
              aria-label="Open menu"
              className="-ml-1 rounded-control p-1.5 text-white hover:bg-white/10 lg:hidden"
            >
              <Menu className="h-5 w-5" />
            </button>

            <nav aria-label="Breadcrumb" className="flex min-w-0 items-center gap-2 text-sm">
              {crumbs.map((crumb, idx) => (
                <span key={`${crumb}-${idx}`} className="flex items-center gap-2 truncate">
                  {idx > 0 && <span className="text-white/40">/</span>}
                  <span className={idx === crumbs.length - 1 ? "font-medium text-white" : "text-white/70"}>
                    {crumb}
                  </span>
                </span>
              ))}
            </nav>

            <div className="ml-auto flex items-center gap-1">
              {me && <NotificationBell key={me.id} accountId={me.id} showMeetings={me.modules.includes("meetings")} />}
              <div className="relative" ref={menuRef}>
                <button
                  type="button"
                  onClick={() => setMenuOpen((v) => !v)}
                  aria-expanded={menuOpen}
                  className="flex items-center gap-2 rounded-control px-2 py-1 hover:bg-white/10"
                >
                  <span className="flex h-8 w-8 items-center justify-center rounded-full bg-white/15 text-xs font-semibold text-white ring-1 ring-white/20">
                    {me ? initials(me.full_name) : "…"}
                  </span>
                  <span className="hidden max-w-40 truncate text-sm text-white sm:block">
                    {me?.full_name}
                  </span>
                  <ChevronDown className="h-4 w-4 text-white/70" aria-hidden="true" />
                </button>
                {menuOpen && (
                  <div className="absolute right-0 mt-2 w-48 rounded-card border border-line bg-surface p-1 text-gray-700 shadow-lg">
                    <button
                      type="button"
                      onClick={logout}
                      className="flex w-full items-center gap-2 rounded-control px-3 py-2 text-left text-sm text-gray-700 hover:bg-gray-100"
                    >
                      <LogOut className="h-4 w-4" aria-hidden="true" />
                      Log out
                    </button>
                  </div>
                )}
              </div>
            </div>
          </div>
        </header>

        <div className="mx-auto w-full max-w-7xl">
          {denied ? (
            <div className="p-8">
              <h1 className="mb-2 text-xl font-semibold text-ink">Access denied</h1>
              <p className="text-sm text-gray-600">
                Your role does not have access to this section. Ask an administrator if you
                need it.
              </p>
            </div>
          ) : (
            children
          )}
        </div>
      </main>
    </div>
  );
}
