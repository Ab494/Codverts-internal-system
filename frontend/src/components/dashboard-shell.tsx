"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import type { LucideIcon } from "lucide-react";
import {
  Briefcase,
  Building2,
  ChevronDown,
  FolderKanban,
  LayoutDashboard,
  ListChecks,
  LogOut,
  Menu,
  Receipt,
  ScrollText,
  ShieldCheck,
  ShoppingCart,
  Target,
  UserCog,
  Users,
  X,
} from "lucide-react";
import { fetchMe, logout } from "@/lib/auth";
import { initials } from "@/lib/format";
import { cn } from "@/lib/cn";

interface NavItem {
  label: string;
  href: string;
  module: string;
  icon: LucideIcon;
  section?: string;
  exact?: boolean;
}

const NAV_ITEMS: NavItem[] = [
  { label: "Dashboard", href: "/dashboard", module: "", icon: LayoutDashboard, exact: true },
  { label: "Clients", href: "/dashboard/clients", module: "clients", icon: Building2 },
  { label: "Leads", href: "/dashboard/leads", module: "sales", icon: Target },
  { label: "Opportunities", href: "/dashboard/opportunities", module: "sales", icon: Briefcase },
  { label: "Sales Orders", href: "/dashboard/sales-orders", module: "sales", icon: ShoppingCart },
  { label: "Projects", href: "/dashboard/projects", module: "projects", icon: FolderKanban },
  { label: "Tasks", href: "/dashboard/tasks", module: "tasks", icon: ListChecks },
  { label: "Invoices", href: "/dashboard/invoices", module: "finance", icon: Receipt },
  { label: "Team", href: "/dashboard/team", module: "team", icon: Users },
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
    icon: LayoutDashboard,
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

function NavLink({
  item,
  pathname,
  onNavigate,
}: {
  item: NavItem;
  pathname: string;
  onNavigate: () => void;
}) {
  const Icon = item.icon;
  const active = item.exact ? pathname === item.href : pathname.startsWith(item.href);
  return (
    <Link
      href={item.href}
      onClick={onNavigate}
      className={cn(
        "flex items-center gap-3 rounded-control px-3 py-2 text-sm transition-colors",
        active ? "bg-[#007bff] text-white" : "text-gray-700 hover:bg-gray-100",
      )}
    >
      <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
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
  const topItems = items.filter((i) => !i.section);
  const sections = Array.from(new Set(items.filter((i) => i.section).map((i) => i.section!)));

  return (
    <div className="flex h-full flex-col p-4">
      <div className="mb-6 flex items-center gap-2 px-1">
        <div className="flex h-8 w-8 items-center justify-center rounded-control bg-[#dc3545] text-sm font-bold text-white">
          C
        </div>
        <div className="text-sm font-semibold text-ink">Codverts Ops</div>
      </div>

      <nav className="flex-1 space-y-1">
        {topItems.map((item) => (
          <NavLink key={item.href} item={item} pathname={pathname} onNavigate={onNavigate} />
        ))}

        {sections.map((section) => {
          const isCollapsed = !!collapsed[section];
          return (
            <div key={section} className="pt-4">
              <button
                type="button"
                onClick={() => onToggle(section)}
                aria-expanded={!isCollapsed}
                className="mb-1 flex w-full items-center justify-between px-3 text-xs font-semibold uppercase tracking-wide text-gray-400 hover:text-gray-600"
              >
                <span>{section}</span>
                <ChevronDown
                  className={cn("h-3.5 w-3.5 transition-transform", isCollapsed && "-rotate-90")}
                  aria-hidden="true"
                />
              </button>
              {!isCollapsed && (
                <div className="space-y-1">
                  {items
                    .filter((i) => i.section === section)
                    .map((item) => (
                      <NavLink key={item.href} item={item} pathname={pathname} onNavigate={onNavigate} />
                    ))}
                </div>
              )}
            </div>
          );
        })}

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

  useEffect(() => {
    function onClick(e: MouseEvent) {
      if (menuRef.current && !menuRef.current.contains(e.target as Node)) setMenuOpen(false);
    }
    document.addEventListener("mousedown", onClick);
    return () => document.removeEventListener("mousedown", onClick);
  }, []);

  function toggleSection(section: string) {
    setCollapsed((prev) => ({ ...prev, [section]: !prev[section] }));
  }

  const visibleItems = NAV_ITEMS.filter((item) => !item.module || me?.modules.includes(item.module));
  const currentItem = NAV_ITEMS.find((item) => (item.exact ? pathname === item.href : pathname.startsWith(item.href)));
  const denied = !!me && !!currentItem && !!currentItem.module && !me.modules.includes(currentItem.module);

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
      collapsed={collapsed}
      onToggle={toggleSection}
      onNavigate={() => setDrawerOpen(false)}
      empty={!isLoading && !!me && visibleItems.length === 0}
    />
  );

  return (
    <div className="flex min-h-screen bg-page">
      <aside className="sticky top-0 hidden h-screen w-60 shrink-0 overflow-y-auto border-r border-line bg-surface lg:block">
        {sidebar}
      </aside>

      {drawerOpen && (
        <div className="fixed inset-0 z-40 lg:hidden">
          <div className="absolute inset-0 bg-black/40" onClick={() => setDrawerOpen(false)} />
          <aside className="absolute inset-y-0 left-0 w-64 overflow-y-auto bg-surface shadow-xl">
            <button
              type="button"
              onClick={() => setDrawerOpen(false)}
              aria-label="Close menu"
              className="absolute right-3 top-3 rounded-control p-1 text-gray-500 hover:bg-gray-100"
            >
              <X className="h-5 w-5" />
            </button>
            {sidebar}
          </aside>
        </div>
      )}

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex h-14 items-center gap-3 bg-[#dc3545] px-4 text-white shadow">
          <button
            type="button"
            onClick={() => setDrawerOpen(true)}
            aria-label="Open menu"
            className="rounded-control p-1.5 text-white hover:bg-white/10 lg:hidden"
          >
            <Menu className="h-5 w-5" />
          </button>

          <nav aria-label="Breadcrumb" className="flex min-w-0 items-center gap-2 text-sm">
            {crumbs.map((crumb, idx) => (
              <span key={`${crumb}-${idx}`} className="flex items-center gap-2 truncate">
                {idx > 0 && <span className="text-white/50">/</span>}
                <span className={idx === crumbs.length - 1 ? "font-medium text-white" : "text-white/70"}>
                  {crumb}
                </span>
              </span>
            ))}
          </nav>

          <div className="relative ml-auto" ref={menuRef}>
            <button
              type="button"
              onClick={() => setMenuOpen((v) => !v)}
              aria-expanded={menuOpen}
              className="flex items-center gap-2 rounded-control px-2 py-1 hover:bg-white/10"
            >
              <span className="flex h-8 w-8 items-center justify-center rounded-full bg-black/20 text-xs font-semibold text-white">
                {me ? initials(me.full_name) : "…"}
              </span>
              <span className="hidden max-w-40 truncate text-sm text-white sm:block">
                {me?.full_name}
              </span>
              <ChevronDown className="h-4 w-4 text-white/70" aria-hidden="true" />
            </button>
            {menuOpen && (
              <div className="absolute right-0 mt-2 w-48 rounded-card border border-line bg-surface p-1 shadow-lg">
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
        </header>

        <main className="flex-1">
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
    </div>
  );
}
