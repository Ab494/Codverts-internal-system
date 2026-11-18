"use client";

import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Plus } from "lucide-react";
import { fetchRoles } from "@/lib/admin-api";
import type { Role } from "@/lib/types";
import { Button } from "@/components/ui/button";
import { RoleModal } from "@/components/role-modal";

export default function RolesPage() {
  const [editing, setEditing] = useState<Role | "new" | null>(null);
  const { data, isLoading, isError } = useQuery({
    queryKey: ["roles"],
    queryFn: fetchRoles,
  });

  return (
    <div className="p-8">
      <div className="mb-6 flex items-start justify-between gap-4">
        <div>
          <h1 className="mb-1 text-xl font-semibold text-gray-900">Roles</h1>
          <p className="text-sm text-gray-500">
            Choose what each role can do. Assign roles to people from the Users page.
          </p>
        </div>
        <Button variant="info" onClick={() => setEditing("new")}>
          <Plus className="h-4 w-4" aria-hidden="true" />
          Add role
        </Button>
      </div>

      {isLoading && <p className="text-sm text-gray-500">Loading...</p>}
      {isError && <p className="text-sm text-red-600">Failed to load roles.</p>}

      {data && (
        <div className="overflow-hidden rounded-lg border border-gray-200 bg-white">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-gray-200 bg-gray-50 text-gray-500">
              <tr>
                <th className="px-4 py-3 font-medium">Role</th>
                <th className="px-4 py-3 font-medium">Description</th>
                <th className="px-4 py-3 font-medium">Permissions</th>
                <th className="px-4 py-3 font-medium">Users</th>
                <th className="px-4 py-3" />
              </tr>
            </thead>
            <tbody>
              {data.results.map((role) => (
                <tr key={role.id} className="border-b border-gray-100 last:border-0">
                  <td className="px-4 py-3 font-medium text-gray-900">{role.name}</td>
                  <td className="px-4 py-3 text-gray-600">{role.description}</td>
                  <td className="px-4 py-3 text-gray-600">{role.permissions.length}</td>
                  <td className="px-4 py-3 text-gray-600">{role.user_count}</td>
                  <td className="px-4 py-3 text-right">
                    <Button variant="info" size="sm" onClick={() => setEditing(role)}>
                      {role.slug === "super-admin" || role.slug === "administrator" ? "View" : "Edit"}
                    </Button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {editing !== null && (
        <RoleModal
          key={editing === "new" ? "new" : editing.id}
          role={editing === "new" ? null : editing}
          onClose={() => setEditing(null)}
        />
      )}
    </div>
  );
}
