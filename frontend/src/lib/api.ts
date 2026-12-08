/** Small fetch wrapper. Every screen calls the backend through this file. */

export const API_URL: string = import.meta.env.VITE_API_URL ?? "http://localhost:8000";

/** Turns a FastAPI error into one readable sentence. */
function errorText(data: unknown, fallback: string): string {
  const detail = (data as { detail?: unknown })?.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    // Validation errors: [{ loc: ["body", "name"], msg: "..." }]
    return detail
      .map((d: { loc?: unknown[]; msg?: string }) => `${String(d.loc?.slice(-1)[0] ?? "field")}: ${d.msg ?? "invalid"}`)
      .join(". ");
  }
  return fallback;
}

/* ---------- Login token ----------
   The token from POST /auth/login is kept in the browser so the user stays
   signed in after a page reload. It expires after 12 hours on the backend. */

const TOKEN_KEY = "agentflow_token";
const USER_KEY = "agentflow_user";

export function saveLogin(login: TokenOut): void {
  localStorage.setItem(TOKEN_KEY, login.access_token);
  localStorage.setItem(USER_KEY, JSON.stringify(login.user));
}

export function clearLogin(): void {
  localStorage.removeItem(TOKEN_KEY);
  localStorage.removeItem(USER_KEY);
}

export function currentUser(): User | null {
  try {
    const raw = localStorage.getItem(USER_KEY);
    return raw ? (JSON.parse(raw) as User) : null;
  } catch {
    return null;
  }
}

async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
  const headers: Record<string, string> = {};
  if (body !== undefined) headers["Content-Type"] = "application/json";
  const token = localStorage.getItem(TOKEN_KEY);
  if (token) headers["Authorization"] = `Bearer ${token}`;

  let res: Response;
  try {
    res = await fetch(`${API_URL}${path}`, {
      method,
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new Error("Backend is not running on the API URL.");
  }
  // Token missing or expired while login is required: go to the Login page.
  if (res.status === 401 && !path.startsWith("/auth/login")) {
    clearLogin();
    if (window.location.pathname !== "/login") window.location.assign("/login");
    throw new Error("Please sign in again.");
  }
  if (res.status === 204) return undefined as T;
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(errorText(data, `${method} ${path} failed with ${res.status}`));
  return data as T;
}

export const apiGet = <T>(path: string) => request<T>("GET", path);
export const apiPost = <T>(path: string, body: unknown) => request<T>("POST", path, body);
export const apiPatch = <T>(path: string, body: unknown) => request<T>("PATCH", path, body);
export const apiPut = <T>(path: string, body: unknown) => request<T>("PUT", path, body);
export const apiDelete = (path: string) => request<void>("DELETE", path);

/* ---------- Types that match the backend responses ---------- */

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

/** GET /registry/providers */
export type Provider = {
  id: string;
  name: string;
  kind: "cloud" | "local";
  base_url: string;
  is_enabled: boolean;
  has_api_key: boolean;
  api_key_masked: string | null;
  created_at: string;
};

/** GET /registry/models */
export type LLMModel = {
  id: string;
  provider_id: string;
  provider_name: string;
  display_name: string;
  model_name: string;
  context_window: number;
  default_temperature: number;
  default_max_tokens: number;
  cost_input_per_1m: string | null;
  cost_output_per_1m: string | null;
  is_enabled: boolean;
  created_at: string;
};

export type ModelSummary = { id: string; display_name: string; model_name: string };

export type AgentStatus = "active" | "paused" | "draft";

/** GET /agents */
export type Agent = {
  id: string;
  name: string;
  description: string;
  system_prompt: string;
  model: ModelSummary;
  fallback_model: ModelSummary | null;
  capabilities: string[];
  temperature: number | null;
  max_tokens: number | null;
  status: AgentStatus;
  tool_count: number;
  created_at: string;
};

/** POST /agents */
export type AgentCreate = {
  name: string;
  description: string;
  system_prompt: string;
  model_id: string;
  fallback_model_id: string | null;
  capabilities: string[];
  temperature: number | null;
  max_tokens: number | null;
  status: AgentStatus;
};

/** GET /tools */
export type Tool = {
  id: string;
  name: string;
  description: string;
  source: string;
  input_schema: Record<string, unknown>;
  config: Record<string, unknown>;
  timeout_seconds: number;
  is_enabled: boolean;
  agents: { id: string; name: string }[];
  created_at: string;
};

/** GET /agents/{id}/tools */
export type AgentTools = { agent_id: string; agent_name: string; tools: Tool[] };

/* ---------- Tools ---------- */

/** GET /tools/builtins */
export type BuiltinTool = { name: string; description: string; input_schema: Record<string, unknown> };

/** POST /tools */
export type ToolCreate = {
  name: string;
  description: string;
  source: "builtin" | "http";
  input_schema: Record<string, unknown>;
  config: Record<string, unknown>;
  timeout_seconds: number;
  is_enabled: boolean;
};

/** POST /tools/{id}/run */
export type ToolRunResult = {
  tool: string;
  ok: boolean;
  output: unknown;
  error: string | null;
  latency_ms: number;
};

/* ---------- Chat and runs ---------- */

export type ChatMessage = { role: "user" | "assistant"; content: string };

export type RunStep = {
  step_index: number;
  step_type: "model_call" | "tool_call" | string;
  status: string;
  model_id: string | null;
  tool_id: string | null;
  input: Record<string, unknown>;
  output: Record<string, unknown>;
  prompt_tokens: number | null;
  completion_tokens: number | null;
  latency_ms: number;
  error: string | null;
};

/** GET /runs */
export type RunSummary = {
  id: string;
  agent_id: string | null;
  agent_name: string | null;
  mode: string;
  input: string;
  output: string | null;
  status: string;
  prompt_tokens: number;
  completion_tokens: number;
  latency_ms: number;
  error: string | null;
  started_at: string;
  finished_at: string | null;
};

/** POST /agents/{id}/chat and GET /runs/{id} */
export type Run = RunSummary & { steps: RunStep[] };

/* ---------- Login ---------- */

export type User = {
  id: string;
  email: string;
  full_name: string;
  role: string;
  last_login_at: string | null;
  created_at: string;
};

/** POST /auth/login */
export type TokenOut = { access_token: string; token_type: string; expires_in: number; user: User };

/* ---------- MCP servers ---------- */

/** GET /mcp/servers */
export type McpServer = {
  id: string;
  name: string;
  description: string;
  transport: "stdio" | "streamable_http" | string;
  command: string | null;
  args: string[];
  /** Only the names. The values may be secrets and never come back. */
  env_keys: string[];
  url: string | null;
  header_keys: string[];
  status: "online" | "offline" | "unknown" | string;
  last_error: string | null;
  last_health_at: string | null;
  tool_count: number;
  is_enabled: boolean;
  is_managed: boolean;
  /** Only for managed servers: is its process running? */
  running: boolean | null;
  created_at: string;
};

/** POST /mcp/servers */
export type McpServerCreate = {
  name: string;
  description: string;
  transport: "stdio" | "streamable_http";
  command: string | null;
  args: string[];
  env: Record<string, string>;
  url: string | null;
  headers: Record<string, string>;
};

/** GET /mcp/servers/{id}/tools */
export type McpTool = { id: string; name: string; mcp_tool: string; description: string; is_enabled: boolean };

/** POST /mcp/servers/{id}/discover */
export type DiscoverResult = {
  server: McpServer;
  added: string[];
  updated: string[];
  disabled: string[];
  skipped: string[];
  tools: McpTool[];
};

/* ---------- Workflows (see docs/workflow-format.md) ---------- */

export type WorkflowNodeType = "input" | "agent" | "output";

export type WorkflowNodeData = {
  label?: string;
  /** Required for agent nodes. */
  agent_id?: string;
  /** What this agent should do. Empty means "Answer the request". */
  instruction?: string;
};

export type WorkflowGraph = {
  nodes: { id: string; type: WorkflowNodeType; position: { x: number; y: number }; data: WorkflowNodeData }[];
  edges: { id?: string; source: string; target: string }[];
};

/** GET /workflows and GET /workflows/{id} */
export type Workflow = {
  id: string;
  name: string;
  description: string;
  graph: WorkflowGraph;
  agent_count: number;
  valid: boolean;
  problem: string | null;
  created_at: string;
};

/** POST /workflows/validate */
export type WorkflowCheck = { valid: boolean; problem: string | null; layers: string[][]; final_node_ids: string[] };
