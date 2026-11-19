"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { EMPLOYMENT_TYPE_LABELS, STATUS_STYLES, fetchTeamMember } from "@/lib/team-api";
import { PersonMeetings } from "@/components/meetings/person-meetings";

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="rounded-lg border border-gray-200 bg-white p-5">
      <h2 className="mb-3 text-sm font-semibold text-gray-900">{title}</h2>
      {children}
    </section>
  );
}

export default function TeamMemberPage() {
  const params = useParams<{ id: string }>();
  const id = Number(params.id);

  const {
    data: m,
    isLoading,
    isError,
  } = useQuery({
    queryKey: ["team-member", id],
    queryFn: () => fetchTeamMember(id),
    enabled: Number.isFinite(id),
  });

  return (
    <div className="p-8">
      <Link href="/dashboard/team" className="text-sm text-gray-500 hover:text-gray-900">
        Back to team
      </Link>

      {isLoading && <p className="mt-4 text-sm text-gray-500">Loading...</p>}
      {isError && <p className="mt-4 text-sm text-red-600">Profile not found.</p>}

      {m && (
        <div className="mt-4 space-y-4">
          <div className="rounded-lg border border-gray-200 bg-white p-6">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <h1 className="text-xl font-semibold text-gray-900">{m.full_name}</h1>
                <p className="text-sm text-gray-600">{m.job_title || "No title"}</p>
                <p className="mt-1 text-xs text-gray-400">{m.employee_id}</p>
              </div>
              <div className="flex gap-2">
                <span className="rounded-full bg-gray-100 px-2 py-1 text-xs font-medium text-gray-700">
                  {EMPLOYMENT_TYPE_LABELS[m.employment_type] ?? m.employment_type}
                </span>
                <span
                  className={`rounded-full px-2 py-1 text-xs font-medium ${
                    STATUS_STYLES[m.employment_status] ?? "bg-gray-100 text-gray-600"
                  }`}
                >
                  {m.employment_status.replace("_", " ")}
                </span>
              </div>
            </div>

            <dl className="mt-5 grid gap-4 text-sm sm:grid-cols-2 lg:grid-cols-3">
              <div>
                <dt className="text-gray-500">Department</dt>
                <dd className="text-gray-900">{m.department_name || "n/a"}</dd>
              </div>
              <div>
                <dt className="text-gray-500">Supervisor</dt>
                <dd className="text-gray-900">{m.supervisor_name || "n/a"}</dd>
              </div>
              <div>
                <dt className="text-gray-500">Specialization</dt>
                <dd className="text-gray-900">{m.specialization || "n/a"}</dd>
              </div>
              <div>
                <dt className="text-gray-500">Email</dt>
                <dd className="text-gray-900">{m.email}</dd>
              </div>
              <div>
                <dt className="text-gray-500">Phone</dt>
                <dd className="text-gray-900">{m.phone || "n/a"}</dd>
              </div>
              <div>
                <dt className="text-gray-500">GitHub</dt>
                <dd>
                  {m.github_url ? (
                    <a
                      href={m.github_url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="text-blue-700 underline"
                    >
                      {m.github_url.replace(/^https?:\/\//, "")}
                    </a>
                  ) : (
                    <span className="text-gray-900">n/a</span>
                  )}
                </dd>
              </div>
              <div>
                <dt className="text-gray-500">Date hired</dt>
                <dd className="text-gray-900">
                  {m.date_hired ? new Date(m.date_hired).toLocaleDateString() : "n/a"}
                </dd>
              </div>
            </dl>
          </div>

          <Section title="Technical skills">
            <div className="flex flex-wrap gap-2">
              {m.skills.map((skill) => (
                <span
                  key={skill.id}
                  className="rounded-full bg-gray-100 px-3 py-1 text-xs text-gray-700"
                >
                  {skill.name}
                </span>
              ))}
              {m.skills.length === 0 && (
                <span className="text-sm text-gray-400">No skills listed.</span>
              )}
            </div>
          </Section>

          <Section title="Assigned systems">
            {m.projects.length === 0 ? (
              <p className="text-sm text-gray-400">No systems to show.</p>
            ) : (
              <ul className="divide-y divide-gray-100">
                {m.projects.map((project) => (
                  <li key={project.id} className="flex items-center justify-between py-2 text-sm">
                    <Link
                      href={`/dashboard/projects/${project.id}`}
                      className="font-medium text-gray-900 hover:underline"
                    >
                      {project.name}
                    </Link>
                    <span className="text-xs text-gray-500">
                      {project.role.replace("_", " ")}, {project.status.replace("_", " ")}
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </Section>

          <Section title="Meetings">
            <PersonMeetings userId={m.user} />
          </Section>

          {m.can_view_private ? (
            <>
              <Section title="Assessments">
                {m.assessments.length === 0 ? (
                  <p className="text-sm text-gray-400">No assessments recorded.</p>
                ) : (
                  <ul className="divide-y divide-gray-100">
                    {m.assessments.map((a) => (
                      <li key={a.id} className="py-3 text-sm">
                        <div className="flex items-center justify-between">
                          <span className="font-medium text-gray-900">{a.title}</span>
                          <span className="text-gray-600">
                            {a.score !== null ? `${a.score}/100` : "No score"}
                          </span>
                        </div>
                        <p className="text-xs text-gray-400">
                          {a.assessment_type}, {new Date(a.assessed_on).toLocaleDateString()}
                          {a.assessed_by_name ? `, by ${a.assessed_by_name}` : ""}
                        </p>
                        {a.notes && <p className="mt-1 text-gray-600">{a.notes}</p>}
                      </li>
                    ))}
                  </ul>
                )}
              </Section>

              <Section title="Recent activity">
                {m.recent_activity.length === 0 ? (
                  <p className="text-sm text-gray-400">No recent activity.</p>
                ) : (
                  <ul className="divide-y divide-gray-100">
                    {m.recent_activity.map((log) => (
                      <li key={log.id} className="flex items-center justify-between py-2 text-sm">
                        <span className="text-gray-900">
                          {log.action.replace("_", " ")} {log.model_label}
                          {log.object_repr ? `: ${log.object_repr}` : ""}
                        </span>
                        <span className="shrink-0 text-xs text-gray-400">
                          {new Date(log.created_at).toLocaleString()}
                        </span>
                      </li>
                    ))}
                  </ul>
                )}
              </Section>
            </>
          ) : (
            <p className="text-xs text-gray-400">
              Assessments and recent activity are visible to HR, administrators and the
              supervisor only.
            </p>
          )}
        </div>
      )}
    </div>
  );
}