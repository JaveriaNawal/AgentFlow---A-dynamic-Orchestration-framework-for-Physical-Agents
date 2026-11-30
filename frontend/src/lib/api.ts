/** Small fetch wrapper. Every screen calls the backend through this file. */

export const API_URL: string = import.meta.env.VITE_API_URL ?? "http://localhost:8000";

export async function apiGet<T>(path: string): Promise<T> {
  const res = await fetch(`${API_URL}${path}`);
  if (!res.ok) throw new Error(`GET ${path} failed with ${res.status}`);
  return res.json() as Promise<T>;
}

export async function apiPost<T>(path: string, body: unknown): Promise<T> {
  const res = await fetch(`${API_URL}${path}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.detail ?? `POST ${path} failed with ${res.status}`);
  return data as T;
}

export type Health = {
  status: "ok" | "degraded";
  api: string;
  database: string;
  redis: string;
};

export type ModelTestResult = {
  provider: string;
  model: string;
  text: string;
  prompt_tokens: number;
  completion_tokens: number;
  latency_ms: number;
};
