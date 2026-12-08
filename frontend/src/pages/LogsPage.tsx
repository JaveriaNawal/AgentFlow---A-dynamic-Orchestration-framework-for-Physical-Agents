import { useEffect, useMemo, useState } from "react";
import { RefreshCw } from "lucide-react";
import RunSteps from "../components/runs/RunSteps";
import { Badge, Button, Card, Field, Input, PageHeader, Panel, Select, StatCard, Table, type Column, type Tone } from "../components/ui";
import { apiGet, type Agent, type Run, type RunSummary } from "../lib/api";

const STATUS_TONE: Record<string, Tone> = { succeeded: "green", failed: "red", running: "amber" };
const seconds = (ms: number) => `${(ms / 1000).toFixed(1)} s`;

const COLUMNS: Column<RunSummary>[] = [
  { header: "Started", render: (r) => new Date(r.started_at).toLocaleString() },
  { header: "Agent", render: (r) => r.agent_name ?? <span className="text-muted">Deleted agent</span> },
  { header: "Request", render: (r) => <span className="block max-w-xs truncate">{r.input}</span> },
  { header: "Status", render: (r) => <Badge tone={STATUS_TONE[r.status] ?? "grey"}>{r.status}</Badge> },
  { header: "Time", render: (r) => seconds(r.latency_ms) },
  { header: "Tokens", render: (r) => r.prompt_tokens + r.completion_tokens },
];

/** Every saved run, newest first, with filters and the steps of the chosen run. */
export default function LogsPage() {
  const [runs, setRuns] = useState<RunSummary[]>([]);
  const [agents, setAgents] = useState<Agent[]>([]);
  const [agentId, setAgentId] = useState("");
  const [status, setStatus] = useState("");
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [selectedId, setSelectedId] = useState<string | null>(null);

  async function load() {
    setLoading(true);
    setError("");
    try {
      const query = agentId ? `/runs?limit=200&agent_id=${agentId}` : "/runs?limit=200";
      setRuns(await apiGet<RunSummary[]>(query));
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    apiGet<Agent[]>("/agents").then(setAgents).catch(() => setAgents([]));
  }, []);

  useEffect(() => {
    load();
    // Load again when the agent filter changes. The other filters work on the loaded rows.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [agentId]);

  const shown = useMemo(() => {
    const text = search.trim().toLowerCase();
    return runs.filter(
      (r) =>
        (!status || r.status === status) &&
        (!text || r.input.toLowerCase().includes(text) || (r.output ?? "").toLowerCase().includes(text)),
    );
  }, [runs, status, search]);

  const failed = shown.filter((r) => r.status === "failed").length;
  const tokens = shown.reduce((n, r) => n + r.prompt_tokens + r.completion_tokens, 0);
  const avg = shown.length ? seconds(shown.reduce((n, r) => n + r.latency_ms, 0) / shown.length) : "No runs";

  return (
    <div>
      <PageHeader
        description="Every saved run with its steps, tokens and time. Newest first, up to 200 runs."
        actions={
          <Button variant="secondary" onClick={load}>
            <RefreshCw size={16} /> Refresh
          </Button>
        }
      />

      {error && <p className="mb-4 rounded-lg bg-red-50 px-4 py-3 text-sm text-danger">{error}</p>}

      <div className="mb-6 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard label="Runs shown" value={shown.length} />
        <StatCard label="Failed" value={failed} />
        <StatCard label="Average time" value={avg} />
        <StatCard label="Tokens used" value={tokens.toLocaleString()} />
      </div>

      <div className="flex flex-col gap-6 lg:flex-row lg:items-start">
        <Card className="min-w-0 flex-1">
          <div className="mb-4 grid gap-3 sm:grid-cols-3">
            <Field label="Agent">
              <Select value={agentId} onChange={(e) => setAgentId(e.target.value)}>
                <option value="">All agents</option>
                {agents.map((a) => (
                  <option key={a.id} value={a.id}>
                    {a.name}
                  </option>
                ))}
              </Select>
            </Field>
            <Field label="Status">
              <Select value={status} onChange={(e) => setStatus(e.target.value)}>
                <option value="">All</option>
                <option value="succeeded">succeeded</option>
                <option value="failed">failed</option>
                <option value="running">running</option>
              </Select>
            </Field>
            <Field label="Search">
              <Input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Words in the request or answer" />
            </Field>
          </div>
          {loading ? (
            <p className="py-8 text-center text-sm text-muted">Loading runs...</p>
          ) : (
            <Table
              columns={COLUMNS}
              rows={shown}
              rowKey={(r) => r.id}
              onRowClick={(r) => setSelectedId(r.id)}
              selectedKey={selectedId ?? undefined}
              empty="No runs match these filters."
            />
          )}
        </Card>

        {selectedId && <RunInspector key={selectedId} runId={selectedId} onClose={() => setSelectedId(null)} />}
      </div>
    </div>
  );
}

function RunInspector({ runId, onClose }: { runId: string; onClose: () => void }) {
  const [run, setRun] = useState<Run | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    apiGet<Run>(`/runs/${runId}`)
      .then(setRun)
      .catch((e) => setError((e as Error).message));
  }, [runId]);

  return (
    <Panel title="Run details" open onClose={onClose}>
      {error && <p className="text-sm text-danger">{error}</p>}
      {!run && !error && <p className="text-sm text-muted">Loading...</p>}
      {run && (
        <>
          <dl className="space-y-2 text-sm">
            <div className="flex justify-between gap-3">
              <dt className="text-muted">Agent</dt>
              <dd>{run.agent_name ?? "Deleted agent"}</dd>
            </div>
            <div className="flex justify-between gap-3">
              <dt className="text-muted">Status</dt>
              <dd>
                <Badge tone={STATUS_TONE[run.status] ?? "grey"}>{run.status}</Badge>
              </dd>
            </div>
            <div className="flex justify-between gap-3">
              <dt className="text-muted">Time</dt>
              <dd>{seconds(run.latency_ms)}</dd>
            </div>
            <div className="flex justify-between gap-3">
              <dt className="text-muted">Tokens</dt>
              <dd>
                {run.prompt_tokens} in · {run.completion_tokens} out
              </dd>
            </div>
            <div className="flex justify-between gap-3">
              <dt className="text-muted">Started</dt>
              <dd>{new Date(run.started_at).toLocaleString()}</dd>
            </div>
          </dl>

          <div>
            <p className="mb-1 text-sm font-medium">Request</p>
            <p className="rounded-lg bg-canvas p-3 text-sm whitespace-pre-wrap">{run.input}</p>
          </div>
          <div>
            <p className="mb-1 text-sm font-medium">{run.status === "failed" ? "Error" : "Answer"}</p>
            <p
              className={`rounded-lg p-3 text-sm whitespace-pre-wrap ${
                run.status === "failed" ? "bg-red-50 text-danger" : "bg-canvas"
              }`}
            >
              {run.status === "failed" ? run.error : run.output}
            </p>
          </div>
          <div>
            <p className="mb-2 text-sm font-medium">Steps</p>
            <RunSteps steps={run.steps} />
          </div>
        </>
      )}
    </Panel>
  );
}
