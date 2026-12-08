import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Badge, Button, Card, Select, StatCard, Table, type Column } from "../components/ui";
import {
  apiGet,
  apiPost,
  type Agent,
  type Health,
  type LLMModel,
  type McpServer,
  type ModelTestResult,
  type RunSummary,
  type Tool,
} from "../lib/api";

const PROVIDERS = ["ollama", "vllm", "openai", "gemini"];

type Counts = { agents: number; active: number; tools: number; models: number; servers: number; online: number };

const RUN_COLUMNS: Column<RunSummary>[] = [
  { header: "Agent", render: (r) => r.agent_name ?? "Deleted agent" },
  {
    header: "Request",
    render: (r) => <span className="block max-w-xs truncate">{r.input}</span>,
  },
  {
    header: "Status",
    render: (r) => <Badge tone={r.status === "succeeded" ? "green" : r.status === "running" ? "amber" : "red"}>{r.status}</Badge>,
  },
  { header: "Time", render: (r) => `${(r.latency_ms / 1000).toFixed(1)} s` },
  { header: "Tokens", render: (r) => r.prompt_tokens + r.completion_tokens },
  { header: "Started", render: (r) => new Date(r.started_at).toLocaleString() },
];

function StatusPill({ value }: { value: string | undefined }) {
  return <Badge tone={value === "ok" ? "green" : value ? "red" : "grey"}>{value ?? "checking"}</Badge>;
}

export default function DashboardPage() {
  const [health, setHealth] = useState<Health | null>(null);
  const [healthError, setHealthError] = useState("");
  const [counts, setCounts] = useState<Counts | null>(null);
  const [runs, setRuns] = useState<RunSummary[]>([]);
  const [provider, setProvider] = useState("ollama");
  const [result, setResult] = useState<ModelTestResult | null>(null);
  const [testError, setTestError] = useState("");
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    apiGet<Health>("/health")
      .then(setHealth)
      .catch(() => setHealthError("Backend is not running on the API URL."));

    Promise.all([
      apiGet<Agent[]>("/agents"),
      apiGet<Tool[]>("/tools"),
      apiGet<LLMModel[]>("/registry/models"),
      apiGet<McpServer[]>("/mcp/servers"),
      apiGet<RunSummary[]>("/runs?limit=100"),
    ])
      .then(([agents, tools, models, servers, recent]) => {
        setCounts({
          agents: agents.length,
          active: agents.filter((a) => a.status === "active").length,
          tools: tools.length,
          models: models.length,
          servers: servers.length,
          online: servers.filter((s) => s.status === "online").length,
        });
        setRuns(recent);
      })
      .catch(() => setCounts(null));
  }, []);

  async function runTest() {
    setLoading(true);
    setResult(null);
    setTestError("");
    try {
      setResult(await apiPost<ModelTestResult>("/models/test", { provider }));
    } catch (e) {
      setTestError((e as Error).message);
    } finally {
      setLoading(false);
    }
  }

  const done = runs.filter((r) => r.status !== "running");
  const succeeded = done.filter((r) => r.status === "succeeded").length;
  const successRate = done.length ? `${Math.round((succeeded / done.length) * 100)}%` : "No runs";
  const avgTime = done.length ? `${(done.reduce((n, r) => n + r.latency_ms, 0) / done.length / 1000).toFixed(1)} s` : "No runs";
  const show = (n: number | undefined) => (counts ? n : "...");

  return (
    <div className="space-y-6">
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard label="Agents" value={show(counts?.agents)} hint={counts ? `${counts.active} active` : undefined} />
        <StatCard label="Tools" value={show(counts?.tools)} hint={counts ? `${counts.models} models available` : undefined} />
        <StatCard label="MCP servers" value={show(counts?.servers)} hint={counts ? `${counts.online} online` : undefined} />
        <StatCard label="Success rate" value={successRate} hint={done.length ? `Last ${done.length} runs · average ${avgTime}` : undefined} />
      </div>

      <Card
        title="Latest runs"
        action={
          <Link to="/playground" className="text-sm font-medium text-brand hover:underline">
            Open Playground
          </Link>
        }
      >
        <Table columns={RUN_COLUMNS} rows={runs.slice(0, 8)} rowKey={(r) => r.id} empty="No runs yet. Chat with an agent in the Playground." />
      </Card>

      <div className="grid gap-6 lg:grid-cols-2">
        <Card title="System status">
          {healthError ? (
            <p className="text-sm text-danger">{healthError}</p>
          ) : (
            <ul className="space-y-3 text-sm">
              <li className="flex justify-between">
                API <StatusPill value={health?.api} />
              </li>
              <li className="flex justify-between">
                PostgreSQL <StatusPill value={health?.database} />
              </li>
              <li className="flex justify-between">
                Redis <StatusPill value={health?.redis} />
              </li>
            </ul>
          )}
        </Card>

        <Card title="Model test">
          <div className="flex gap-3">
            <Select value={provider} onChange={(e) => setProvider(e.target.value)} className="flex-1">
              {PROVIDERS.map((p) => (
                <option key={p}>{p}</option>
              ))}
            </Select>
            <Button onClick={runTest} disabled={loading}>
              {loading ? "Testing..." : "Send test"}
            </Button>
          </div>
          {testError && <p className="mt-4 text-sm text-danger">{testError}</p>}
          {result && (
            <div className="mt-4 space-y-2 text-sm">
              <p className="rounded-lg bg-canvas p-3">{result.text}</p>
              <p className="text-muted">
                {result.model} · {result.latency_ms} ms · {result.prompt_tokens + result.completion_tokens} tokens
              </p>
            </div>
          )}
        </Card>
      </div>
    </div>
  );
}
