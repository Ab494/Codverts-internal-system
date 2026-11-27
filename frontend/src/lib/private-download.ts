import { apiClient } from "./api-client";

export async function downloadPrivateFile(path: string, name: string) {
  const { data } = await apiClient.get<Blob>(path, { responseType: "blob" });
  const url = URL.createObjectURL(data);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = name;
  anchor.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
