/*
  Sample data for the Models & Resources screen.
  The field names match Javeria's database tables "providers" and "models"
  (backend/app/db/models.py), so on 8 Dec this file is simply replaced by
  real calls in src/lib/api.ts.
*/

export type Provider = {
  id: string;
  name: string; // openai, gemini, ollama, vllm
  kind: "cloud" | "local";
  base_url: string;
  /** The backend never sends the key back. It only says whether one is saved. */
  has_api_key: boolean;
  is_enabled: boolean;
};

export type Model = {
  id: string;
  provider_id: string;
  display_name: string;
  /** Exact name sent to the provider API. */
  model_name: string;
  context_window: number;
  default_temperature: number;
  default_max_tokens: number;
  is_enabled: boolean;
  /** Average latency from saved runs. Empty until the model has been used. */
  avg_latency_ms?: number;
};

export const PROVIDERS: Provider[] = [
  { id: "p1", name: "openai", kind: "cloud", base_url: "https://api.openai.com/v1", has_api_key: false, is_enabled: true },
  { id: "p2", name: "gemini", kind: "cloud", base_url: "https://generativelanguage.googleapis.com", has_api_key: true, is_enabled: true },
  { id: "p3", name: "ollama", kind: "local", base_url: "http://localhost:11434", has_api_key: false, is_enabled: true },
  { id: "p4", name: "vllm", kind: "local", base_url: "http://localhost:8001/v1", has_api_key: false, is_enabled: true },
];

/* These are the models the team tested on 2 Dec. */
export const MODELS: Model[] = [
  {
    id: "m1",
    provider_id: "p2",
    display_name: "Gemini Flash-Lite",
    model_name: "gemini-3.5-flash-lite",
    context_window: 1000000,
    default_temperature: 0.2,
    default_max_tokens: 1024,
    is_enabled: true,
    avg_latency_ms: 2754,
  },
  {
    id: "m2",
    provider_id: "p4",
    display_name: "Qwen2.5 3B Instruct",
    model_name: "Qwen/Qwen2.5-3B-Instruct",
    context_window: 8192,
    default_temperature: 0.2,
    default_max_tokens: 1024,
    is_enabled: true,
    avg_latency_ms: 809,
  },
  {
    id: "m3",
    provider_id: "p3",
    display_name: "Llama 3.1 8B",
    model_name: "llama3.1:8b",
    context_window: 8192,
    default_temperature: 0.2,
    default_max_tokens: 1024,
    is_enabled: true,
    avg_latency_ms: 800,
  },
];

/** Order the orchestrator tries models in when one fails: cloud first, then local. */
export const FALLBACK_CHAIN: string[] = ["m1", "m2", "m3"];
