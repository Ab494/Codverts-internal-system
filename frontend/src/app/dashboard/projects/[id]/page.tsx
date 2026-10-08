"use client";

import { useState } from "react";
import { useParams } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { fetchProject } from "@/lib/projects-api";
import { CreateInvoiceModal } from "@/components/create-invoice-modal";

const STATUS_STYLES: Record<string, string> = {
  planning: "bg-gray-100 text-gray-700",
  active: "bg-green-100 text-green-700",
  on_hold: "bg-yellow-100 text-yellow-700",
  completed: "bg-blue-100 text-blue-700",
  cancelled: "bg-red-100 text-red-700",
};

export default function ProjectDetailPage() {
  const params = useParams();
  const id = Number(params.id);
  const [showInvoice, setShowInvoice] = useState(false);

  const { data: project, isLoading, isError } = useQuery({
    queryKey: ["project", id],
    queryFn: () => fetchProject(id),
    enabled: !Number.isNaN(id),
  });

  if (isLoading) return <div className="p-8 text-sm text-gray-500">Loading...</div>;
  if (isError || !project)
    return <div className="p-8 text-sm text-red-600">Project not found.</div>;

  return (
    <div className="p-8">
      <div className="mb-1 flex max-w-2xl items-center justify-between">
        <h1 className="text-xl font-semibold text-gray-900">{project.name}</h1>
        <button
          onClick={() => setShowInvoice(true)}
          className="rounded-md bg-gray-900 px-3 py-1.5 text-xs font-medium text-white hover:bg-gray-800"
        >
          Create Invoice
        </button>
      </div>
      <p className="mb-6 text-sm text-gray-500">{project.client_name}</p>

      <div className="grid max-w-2xl grid-cols-2 gap-4 rounded-lg border border-gray-200 bg-white p-6 text-sm">
        <div>
          <p className="text-gray-500">Status</p>
          <span
            className={`mt-1 inline-block rounded-full px-2 py-1 text-xs font-medium ${STATUS_STYLES[project.status]}`}
          >
            {project.status}
          </span>
        </div>
        <div>
          <p className="text-gray-500">Priority</p>
          <p className="font-medium text-gray-900">{project.priority}</p>
        </div>
        <div>
          <p className="text-gray-500">Project Manager</p>
          <p className="font-medium text-gray-900">
            {project.project_manager_name || "Unassigned"}
          </p>
        </div>
        <div>
          <p className="text-gray-500">Sales Order</p>
          <p className="font-medium text-gray-900">
            {project.sales_order_reference || "—"}
          </p>
        </div>
        <div>
          <p className="text-gray-500">Start Date</p>
          <p className="font-medium text-gray-900">{project.start_date || "—"}</p>
        </div>
        <div>
          <p className="text-gray-500">Deadline</p>
          <p className="font-medium text-gray-900">{project.deadline || "—"}</p>
        </div>
      </div>

      {(project.repository_url || project.linear_project_url || project.production_url) && (
        <div className="mt-6 max-w-2xl rounded-lg border border-gray-200 bg-white p-6 text-sm">
          <h2 className="mb-3 font-semibold text-gray-900">Links</h2>
          <div className="space-y-2">
            {project.repository_url && (
              <a
                href={project.repository_url}
                target="_blank"
                rel="noopener noreferrer"
                className="block text-blue-600 hover:underline"
              >
                Repository
              </a>
            )}
            {project.linear_project_url && (
              <a
                href={project.linear_project_url}
                target="_blank"
                rel="noopener noreferrer"
                className="block text-blue-600 hover:underline"
              >
                Linear Board
              </a>
            )}
            {project.production_url && (
              <a
                href={project.production_url}
                target="_blank"
                rel="noopener noreferrer"
                className="block text-blue-600 hover:underline"
              >
                Production Site
              </a>
            )}
          </div>
        </div>
      )}

      <h2 className="mb-3 mt-8 text-sm font-semibold text-gray-900">Team</h2>
      {project.project_members.length === 0 ? (
        <p className="text-sm text-gray-400">No members assigned yet.</p>
      ) : (
        <div className="max-w-2xl space-y-2">
          {project.project_members.map((member) => (
            <div
              key={member.id}
              className="flex items-center justify-between rounded-md border border-gray-200 bg-white p-3 text-sm"
            >
              <span className="font-medium text-gray-900">{member.user_name}</span>
              <span className="text-gray-500">{member.role.replace("_", " ")}</span>
            </div>
          ))}
        </div>
      )}

      {showInvoice && (
        <CreateInvoiceModal projectId={id} onClose={() => setShowInvoice(false)} />
      )}
    </div>
  );
}
