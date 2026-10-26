"use client";
import { useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { fetchMe, logout } from "@/lib/auth";

interface NavItem {
  label: string;
  href: string;
  module: string;
  section?: string;
}

const NAV_ITEMS: NavItem[] = [
  { label: "Clients", href: "/dashboard/clients", module: "clients" },
  { label: "Leads", href: "/dashboard/leads", module: "sales" },
  { label: "Opportunities", href: "/dashboard/opportunities", module: "sales" },
  { label: "Sales Orders", href: "/dashboard/sales-orders", module: "sales" },
  { label: "Projects", href: "/dashboard/projects", module: "projects" },
  { label: "Invoices", href: "/dashboard/invoices", module: "finance" },
  { label: "Team", href: "/dashboard/team", module: "team" },
  {
    label: "Users",
    href: "/dashboard/admin/users",
    module: "administration",
    section: "Administration",
  },
  {
    label: "Roles",
    href: "/dashboard/admin/roles",
    module: "administration",
    section: "Administration",
  },
  {
    label: "Departments",
    href: "/dashboard/admin/departments",
    module: "organization",
    section: "Administration",
  },
  {
    label: "Audit Logs",
    href: "/dashboard/admin/audit-logs",
    module: "administration",
    section: "Administration",
  },
];

export function DashboardShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
    const [collapsed, setCollapsed] = useState<Record<string, boolean>>({});

  function toggleSection(section: string) {
    setCollapsed((prev) => ({ ...prev, [section]: !prev[section] }));
  }
  const { data: me, isLoading } = useQuery({ queryKey: ["me"], queryFn: fetchMe });

  const visibleItems = NAV_ITEMS.filter((item) => me?.modules.includes(item.module));
  const currentItem = NAV_ITEMS.find((item) => pathname.startsWith(item.href));
  const denied = !!me && !!currentItem && !me.modules.includes(currentItem.module);

  return (
    <div className="flex min-h-screen bg-gray-50">
      <aside className="w-56 border-r border-gray-200 bg-white p-4">
        <div className="mb-1 text-sm font-semibold text-gray-900">Codverts Ops</div>
        {me && <div className="mb-6 truncate text-xs text-gray-500">{me.full_name}</div>}
        <nav className="space-y-1">
          {visibleItems.map((item, idx) => {
            const showHeading =
              item.section && item.section !== visibleItems[idx - 1]?.section;
            const isCollapsed = !!item.section && !!collapsed[item.section];
            if (isCollapsed && !showHeading) return null;
            return (
              <div key={item.href} className={isCollapsed ? "[&>a]:hidden" : ""}>
                {showHeading && (
                  <button
                    type="button"
                    onClick={() => toggleSection(item.section!)}
                    aria-expanded={!isCollapsed}
                    className="mb-1 mt-5 flex w-full items-center justify-between px-3 text-xs font-semibold uppercase tracking-wide text-gray-400 hover:text-gray-600"
                  >
                    <span>{item.section}</span>
                    <span aria-hidden="true">{isCollapsed ? "▸" : "▾"}</span>
                  </button>
                )}
                <Link
                  href={item.href}
                  className={`block rounded-md px-3 py-2 text-sm ${
                    pathname.startsWith(item.href)
                      ? "bg-gray-900 text-white"
                      : "text-gray-700 hover:bg-gray-100"
                  }`}
                >
                  {item.label}
                </Link>
              </div>
            );
          })}
          {!isLoading && me && visibleItems.length === 0 && (
            <p className="px-3 py-2 text-xs text-gray-500">
              No sections are available for your role yet.
            </p>
          )}
        </nav>
        <button
          onClick={logout}
          className="mt-8 w-full rounded-md border border-gray-200 px-3 py-2 text-left text-sm text-gray-600 hover:bg-gray-100"
        >
          Log out
        </button>
      </aside>
      <main className="flex-1">
        {denied ? (
          <div className="p-8">
            <h1 className="mb-2 text-xl font-semibold text-gray-900">Access denied</h1>
            <p className="text-sm text-gray-600">
              Your role does not have access to this section. Ask an administrator if you
              need it.
            </p>
          </div>
        ) : (
          children
        )}
      </main>
    </div>
  );
}