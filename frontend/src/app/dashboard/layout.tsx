"use client";

import "./enterprise.css";

import { ProtectedRoute } from "@/components/protected-route";
import { DashboardShell } from "@/components/dashboard-shell";

export default function DashboardLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <ProtectedRoute>
      <DashboardShell>
        <div className="dashboard-enterprise">
          {children}
        </div>
      </DashboardShell>
    </ProtectedRoute>
  );
}