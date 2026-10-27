import { apiClient } from "./api-client";
import { PaginatedResponse, Skill, TeamMember, TeamMemberDetail } from "./types";

export const EMPLOYMENT_TYPE_LABELS: Record<string, string> = {
  full_time: "Full time",
  part_time: "Part time",
  intern: "Intern",
  contractor: "Contractor",
};

export const STATUS_STYLES: Record<string, string> = {
  active: "bg-green-100 text-green-700",
  on_leave: "bg-amber-100 text-amber-800",
  suspended: "bg-red-100 text-red-700",
  terminated: "bg-gray-100 text-gray-500",
};

export interface TeamParams {
  page?: number;
  search?: string;
  employment_type?: string;
}

export async function fetchTeam(params: TeamParams) {
  const clean = Object.fromEntries(
    Object.entries(params).filter(([, v]) => v !== undefined && v !== "")
  );
  const { data } = await apiClient.get<PaginatedResponse<TeamMember>>("/team/", {
    params: clean,
  });
  return data;
}

export async function fetchTeamMember(id: number) {
  const { data } = await apiClient.get<TeamMemberDetail>(`/team/${id}/`);
  return data;
}
async function fetchAllPages<T>(url: string) {
  const out: T[] = [];
  for (let page = 1; page <= 20; page++) {
    const { data } = await apiClient.get<PaginatedResponse<T> | T[]>(url, { params: { page } });
    if (Array.isArray(data)) return data;
    out.push(...data.results);
    if (!data.next) break;
  }
  return out;
}

export const fetchSkills = () => fetchAllPages<Skill>("/skills/");
export const fetchAllTeam = () => fetchAllPages<TeamMember>("/team/");

export async function createSkill(name: string) {
  const { data } = await apiClient.post<Skill>("/skills/", { name });
  return data;
}
