import { apiClient } from "./api-client";

export interface KinInput {
  full_name: string;
  relationship: string;
  phone: string;
  alternative_phone: string;
  email: string;
  address: string;
  is_primary: boolean;
}

export interface KinContact extends KinInput {
  id: number;
}

const endpoint = (id: string) => `/people/employees/${id}/next-of-kin/`;

export async function fetchKin(id: string, signal: AbortSignal) {
  const { data } = await apiClient.get<KinContact[]>(endpoint(id), { signal });
  return data;
}

export async function saveKin(id: string, pk: number | undefined, input: KinInput, signal: AbortSignal) {
  if (pk === undefined) await apiClient.post(endpoint(id), input, { signal });
  else await apiClient.patch(`${endpoint(id)}${pk}/`, input, { signal });
}

export async function removeKin(id: string, pk: number, signal: AbortSignal) {
  await apiClient.delete(`${endpoint(id)}${pk}/`, { signal });
}
