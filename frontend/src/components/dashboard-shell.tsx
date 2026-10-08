"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { logout } from "@/lib/auth";

const NAV_ITEMS = [
  { label: "Clients", href: "/dashboard/clients" },
  { label: "Leads", href: "/dashboard/leads" },
  { label: "Opportunities", href: "/dashboard/opportunities" },
  { label: "Sales Orders", href: "/dashboard/sales-orders" },
  { label: "Projects", href: "/dashboard/projects" },
  { label: "Invoices", href: "/dashboard/invoices" },
];

export function DashboardShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();

  return (
    <div className="flex min-h-screen bg-gray-50">
      <aside className="w-56 border-r border-gray-200 bg-white p-4">
        <div className="mb-6 text-sm font-semibold text-gray-900">
          Codverts Ops
        </div>
        <nav className="space-y-1">
          {NAV_ITEMS.map((item) => (
            <Link
              key={item.href}
              href={item.href}
              className={`block rounded-md px-3 py-2 text-sm ${
                pathname.startsWith(item.href)
                  ? "bg-gray-900 text-white"
                  : "text-gray-700 hover:bg-gray-100"
              }`}
            >
              {item.label}
            </Link>
          ))}
        </nav>
        <button
          onClick={logout}
          className="mt-8 w-full rounded-md border border-gray-200 px-3 py-2 text-left text-sm text-gray-600 hover:bg-gray-100"
        >
          Log out
        </button>
      </aside>
      <main className="flex-1">{children}</main>
    </div>
  );
}