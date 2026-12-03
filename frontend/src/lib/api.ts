import { authClient } from "@/lib/auth/client";

export const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8500";

/** fetch() against the backend with the signed-in user's token attached. */
export async function apiFetch(path: string, init: RequestInit = {}): Promise<Response> {
  const { data } = await authClient.token();
  const headers = new Headers(init.headers);
  if (data?.token) headers.set("Authorization", `Bearer ${data.token}`);
  if (init.body) headers.set("Content-Type", "application/json");
  return fetch(`${API_URL}${path}`, { ...init, headers });
}
