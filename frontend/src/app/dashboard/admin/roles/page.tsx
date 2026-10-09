"use client";

import { useQuery } from "@tanstack/react-query";
import { fetchRoles } from "@/lib/admin-api";

export default function RolesPage() {
  const { data, isLoading, isError } = useQuery({
    queryKey: ["roles"],
    queryFn: fetchRoles,
  });

  return (
    <div className="p-8">
      <h1 className="mb-1 text-xl font-semibold text-gray-900">Roles</h1>
      <p className="mb-6 text-sm text-gray-500">
        Which modules each role can open is defined in the permission matrix. Assign
        roles to people from the Users page.
      </p>

      {isLoading && <p className="text-sm text-gray-500">Loading...</p>}
      {isError && <p className="text-sm text-red-600">Failed to load roles.</p>}

      {data && (
        <div className="overflow-hidden rounded-lg border border-gray-200 bg-white">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-gray-200 bg-gray-50 text-gray-500">
              <tr>
                <th className="px-4 py-3 font-medium">Role</th>
                <th className="px-4 py-3 font-medium">Description</th>
                <th className="px-4 py-3 font-medium">Users</th>
              </tr>
            </thead>
            <tbody>
              {data.results.map((role) => (
                <tr key={role.id} className="border-b border-gray-100 last:border-0">
                  <td className="px-4 py-3 font-medium text-gray-900">{role.name}</td>
                  <td className="px-4 py-3 text-gray-600">{role.description}</td>
                  <td className="px-4 py-3 text-gray-600">{role.user_count}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}