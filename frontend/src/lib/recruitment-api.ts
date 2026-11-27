import { apiClient } from "./api-client";
import type { PaginatedResponse } from "./types";

export const VACANCY_STATUSES = { open: "Open", on_hold: "On hold", closed: "Closed" };
export const APPLICANT_STAGES = {
  applied: "Applied", interview: "Interview", offer: "Offer", hired: "Hired", not_selected: "Not selected",
};

export type VacancyStatus = keyof typeof VACANCY_STATUSES;
export type ApplicantStage = keyof typeof APPLICANT_STAGES;

export interface VacancyInput {
  title: string;
  department: number | null;
  description: string;
  closes_on: string | null;
  status: VacancyStatus;
}
export interface Vacancy extends VacancyInput {
  id: number;
  department_name: string;
}
export interface ApplicantInput {
  name: string;
  email: string;
  vacancy: number;
  stage: ApplicantStage;
  notes: string;
}
export interface Applicant extends ApplicantInput {
  id: number;
  vacancy_title: string;
}

const vacancies = "/people/vacancies/";
const applicants = "/people/applicants/";

export async function fetchVacancies(page: number, search: string, status: string, signal: AbortSignal) {
  const { data } = await apiClient.get<PaginatedResponse<Vacancy>>(vacancies, {
    params: { page, search: search.trim() || undefined, status: status || undefined }, signal,
  });
  return data;
}

export async function fetchApplicants(page: number, search: string, stage: string, vacancy: string, signal: AbortSignal) {
  const { data } = await apiClient.get<PaginatedResponse<Applicant>>(applicants, {
    params: { page, search: search.trim() || undefined, stage: stage || undefined, vacancy: vacancy || undefined }, signal,
  });
  return data;
}

export async function fetchVacancyOptions(signal: AbortSignal) {
  const { data } = await apiClient.get<{ id: number; title: string; status_label: string }[]>(`${vacancies}options/`, { signal });
  return data;
}

export async function fetchRecruitmentDepartments(signal: AbortSignal) {
  const { data } = await apiClient.get<{ id: number; name: string }[]>(`${vacancies}departments/`, { signal });
  return data;
}

export async function saveVacancy(id: number | undefined, input: VacancyInput) {
  if (id === undefined) await apiClient.post(vacancies, input);
  else await apiClient.patch(`${vacancies}${id}/`, input);
}

export async function saveApplicant(id: number | undefined, input: ApplicantInput) {
  if (id === undefined) await apiClient.post(applicants, input);
  else await apiClient.patch(`${applicants}${id}/`, input);
}
