import { useEffect, useState } from "react";
import { HeartPulse, Play, Plus, RefreshCw, Search, Square, Trash2, Wand2 } from "lucide-react";
import {
  Badge,
  Button,
  Card,
  Field,
  Input,
  Modal,
  PageHeader,
  Panel,
  Select,
  StatCard,
  Table,
  TextArea,
  type Column,
  type Tone,
} from "../components/ui";
import {
  apiDelete,
  apiGet,
  apiPatch,
  apiPost,
  type DiscoverResult,
  type McpServer,
  type McpServerCreate,
  type McpTool,
  type Tool,
  type ToolRunResult,
} from "../lib/api";

const STATUS_TONE: Record<string, Tone> = { online: "green", offline: "red", unknown: "grey" };
const TRANSPORT_LABEL: Record<string, string> = { stdio: "stdio", streamable_http: "HTTP" };
const pretty = (value: unknown) => JSON.stringify(value, null, 2);

/** "KEY=value" lines to an object. Empty lines are skipped. */
function parsePairs(text: string): Record<string, string> {
  const out: Record<string, string> = {};
  for (const line of text.split("\n")) {
    const i = line.indexOf("=");
    if (i > 0) out[line.slice(0, i).trim()] = line.slice(i + 1).trim();
  }
  return out;
}

const lines = (text: string) => text.split("\n").map((l) => l.trim()).filter(Boolean);

export default function McpServersPage() {
  const [servers, setServers] = useState<McpServer[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [selected, setSelected] = useState<McpServer | null>(null);
  const [addOpen, setAddOpen] = useState(false);
  const [wizardOpen, setWizardOpen] = useState(false);

  async function load() {
    setLoading(true);
    setError("");
    try {
      setServers(await apiGet<McpServer[]>("/mcp/servers"));
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    load();
  }, []);

  const replaceServer = (s: McpServer) => {
    setServers((list) => list.map((x) => (x.id === s.id ? s : x)));
    setSelected(s);
  };
  const addServer = (s: McpServer) => {
    setServers((list) => [...list, s]);
    setSelected(s);
  };

  const columns: Column<McpServer>[] = [
    {
      header: "Server",
      render: (s) => (
        <div>
          <p className="font-mono font-medium">{s.name}</p>
          <p className="max-w-sm truncate text-xs text-muted">{s.description || "No description"}</p>
        </div>
      ),
    },
    { header: "Transport", render: (s) => <Badge tone="blue">{TRANSPORT_LABEL[s.transport] ?? s.transport}</Badge> },
    { header: "Type", render: (s) => (s.is_managed ? "Made in AgentFlow" : "External") },
    { header: "Tools", render: (s) => s.tool_count },
    {
      header: "Status",
      render: (s) => (
        <div className="flex flex-wrap gap-1">
          <Badge tone={STATUS_TONE[s.status] ?? "grey"}>{s.status}</Badge>
          {!s.is_enabled && <Badge tone="grey">disabled</Badge>}
        </div>
      ),
    },
  ];

  return (
    <div>
      <PageHeader
        description="Connect MCP servers, discover their tools and make new servers from AgentFlow tools."
        actions={
          <>
            <Button variant="secondary" onClick={load}>
              <RefreshCw size={16} /> Refresh
            </Button>
            <Button variant="secondary" onClick={() => setWizardOpen(true)}>
              <Wand2 size={16} /> Create server
            </Button>
            <Button onClick={() => setAddOpen(true)}>
              <Plus size={16} /> Connect server
            </Button>
          </>
        }
      />

      {error && <p className="mb-4 rounded-lg bg-red-50 px-4 py-3 text-sm text-danger">{error}</p>}

      <div className="mb-6 grid gap-4 sm:grid-cols-3">
        <StatCard label="Servers" value={servers.length} />
        <StatCard label="Online" value={servers.filter((s) => s.status === "online").length} />
        <StatCard label="Tools from servers" value={servers.reduce((n, s) => n + s.tool_count, 0)} />
      </div>

      <div className="flex flex-col gap-6 lg:flex-row lg:items-start">
        <Card title="Server registry" className="min-w-0 flex-1">
          {loading ? (
            <p className="py-8 text-center text-sm text-muted">Loading servers...</p>
          ) : (
            <Table
              columns={columns}
              rows={servers}
              rowKey={(s) => s.id}
              onRowClick={setSelected}
              selectedKey={selected?.id}
              empty="No MCP servers yet. Click Connect server or Create server."
            />
          )}
        </Card>

        {selected && (
          <ServerInspector
            key={selected.id}
            server={selected}
            onClose={() => setSelected(null)}
            onSaved={replaceServer}
            onDeleted={(id) => {
              setServers((list) => list.filter((x) => x.id !== id));
              setSelected(null);
            }}
          />
        )}
      </div>

      <ConnectServerModal
        open={addOpen}
        onClose={() => setAddOpen(false)}
        onCreated={(s) => {
          addServer(s);
          setAddOpen(false);
        }}
      />
      <CreateServerWizard
        open={wizardOpen}
        onClose={() => setWizardOpen(false)}
        onCreated={(s) => {
          addServer(s);
          setWizardOpen(false);
        }}
      />
    </div>
  );
}

/* ---------- Connect an existing MCP server ---------- */

const EMPTY_CONNECT = {
  name: "",
  description: "",
  transport: "stdio" as "stdio" | "streamable_http",
  command: "",
  args: "",
  env: "",
  url: "",
  headers: "",
};

function ConnectServerModal({
  open,
  onClose,
  onCreated,
}: {
  open: boolean;
  onClose: () => void;
  onCreated: (s: McpServer) => void;
}) {
  const [form, setForm] = useState(EMPTY_CONNECT);
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);

  const set = (field: keyof typeof EMPTY_CONNECT) => (e: { target: { value: string } }) =>
    setForm((f) => ({ ...f, [field]: e.target.value }));

  function close() {
    setForm(EMPTY_CONNECT);
    setError("");
    onClose();
  }

  async function submit() {
    setError("");
    if (!/^[a-z][a-z0-9_-]{1,40}$/.test(form.name))
      return setError("Name: small letters, digits, _ and -, starting with a letter (2 to 41 characters).");
    const stdio = form.transport === "stdio";
    if (stdio && !form.command.trim()) return setError("A stdio server needs a command.");
    if (!stdio && !/^https?:\/\//.test(form.url.trim())) return setError("The URL must start with http:// or https://");

    const body: McpServerCreate = {
      name: form.name,
      description: form.description.trim(),
      transport: form.transport,
      command: stdio ? form.command.trim() : null,
      args: stdio ? lines(form.args) : [],
      env: stdio ? parsePairs(form.env) : {},
      url: stdio ? null : form.url.trim(),
      headers: stdio ? {} : parsePairs(form.headers),
    };

    setSaving(true);
    try {
      // The backend saves the server and checks it at once.
      const created = await apiPost<McpServer>("/mcp/servers", body);
      setForm(EMPTY_CONNECT);
      onCreated(created);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setSaving(false);
    }
  }

  return (
    <Modal
      title="Connect MCP server"
      open={open}
      onClose={close}
      footer={
        <>
          <Button variant="secondary" onClick={close}>
            Cancel
          </Button>
          <Button onClick={submit} disabled={saving}>
            {saving ? "Connecting..." : "Connect and check"}
          </Button>
        </>
      }
    >
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Name" hint="Small letters, digits, _ and -. Tools get this name in front.">
          <Input value={form.name} onChange={set("name")} placeholder="demo" className="font-mono" />
        </Field>
        <Field label="Transport">
          <Select value={form.transport} onChange={set("transport")}>
            <option value="stdio">stdio (a program on this PC)</option>
            <option value="streamable_http">Streamable HTTP (a web address)</option>
          </Select>
        </Field>
      </div>
      <Field label="Description">
        <Input value={form.description} onChange={set("description")} placeholder="Demo restaurant menu tools" />
      </Field>

      {form.transport === "stdio" ? (
        <>
          <Field label="Command" hint="The program to start, for example the python.exe of the backend .venv.">
            <Input
              value={form.command}
              onChange={set("command")}
              placeholder="C:\FYP\agentflow\backend\.venv\Scripts\python.exe"
              className="font-mono"
            />
          </Field>
          <Field label="Arguments" hint="One per line. Paths are relative to the backend folder.">
            <TextArea value={form.args} onChange={set("args")} placeholder="mcp_servers/demo_server.py" className="font-mono text-xs" />
          </Field>
          <Field label="Environment variables" hint="One KEY=value per line. Values are saved but never shown again.">
            <TextArea value={form.env} onChange={set("env")} placeholder="GITHUB_TOKEN=..." className="font-mono text-xs" />
          </Field>
        </>
      ) : (
        <>
          <Field label="URL">
            <Input value={form.url} onChange={set("url")} placeholder="http://127.0.0.1:9001/mcp" className="font-mono" />
          </Field>
          <Field label="Headers" hint="One Name=value per line, for example an API key. Values are never shown again.">
            <TextArea value={form.headers} onChange={set("headers")} placeholder="Authorization=Bearer ..." className="font-mono text-xs" />
          </Field>
        </>
      )}
      {error && <p className="text-sm text-danger">{error}</p>}
    </Modal>
  );
}

/* ---------- Wizard: make a new MCP server from built in tools ---------- */

const STEPS = ["Name", "Tools", "Review"];

function CreateServerWizard({
  open,
  onClose,
  onCreated,
}: {
  open: boolean;
  onClose: () => void;
  onCreated: (s: McpServer) => void;
}) {
  const [step, setStep] = useState(0);
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [tools, setTools] = useState<Tool[]>([]);
  const [picked, setPicked] = useState<string[]>([]);
  const [startNow, setStartNow] = useState(true);
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (open) {
      apiGet<Tool[]>("/tools")
        .then((list) => setTools(list.filter((t) => t.source === "builtin")))
        .catch((e) => setError((e as Error).message));
    }
  }, [open]);

  function close() {
    setStep(0);
    setName("");
    setDescription("");
    setPicked([]);
    setError("");
    onClose();
  }

  function next() {
    setError("");
    if (step === 0 && !/^[a-z][a-z0-9_-]{1,40}$/.test(name))
      return setError("Name: small letters, digits, _ and -, starting with a letter.");
    if (step === 1 && picked.length === 0) return setError("Choose at least one tool.");
    setStep((s) => s + 1);
  }

  async function create() {
    setError("");
    setSaving(true);
    try {
      let server = await apiPost<McpServer>("/mcp/servers/managed", { name, description, tool_ids: picked });
      if (startNow) server = await apiPost<McpServer>(`/mcp/servers/${server.id}/start`, {});
      close();
      onCreated(server);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setSaving(false);
    }
  }

  const toggle = (id: string) => setPicked((p) => (p.includes(id) ? p.filter((x) => x !== id) : [...p, id]));

  return (
    <Modal
      title="Create MCP server"
      open={open}
      onClose={close}
      footer={
        <>
          <Button variant="secondary" onClick={step === 0 ? close : () => setStep((s) => s - 1)}>
            {step === 0 ? "Cancel" : "Back"}
          </Button>
          {step < STEPS.length - 1 ? (
            <Button onClick={next}>Next</Button>
          ) : (
            <Button onClick={create} disabled={saving}>
              {saving ? "Creating..." : "Create server"}
            </Button>
          )}
        </>
      }
    >
      <ol className="flex gap-2 text-xs">
        {STEPS.map((label, i) => (
          <li
            key={label}
            className={`flex-1 rounded-lg px-3 py-2 text-center ${
              i === step ? "bg-brand text-white" : i < step ? "bg-brand-soft text-success" : "bg-canvas text-muted"
            }`}
          >
            {i + 1}. {label}
          </li>
        ))}
      </ol>

      {step === 0 && (
        <>
          <p className="text-sm text-muted">
            AgentFlow will serve the tools you choose over MCP, so other MCP clients can use them too.
          </p>
          <Field label="Name" hint="Small letters, digits, _ and -.">
            <Input value={name} onChange={(e) => setName(e.target.value)} placeholder="maths_tools" className="font-mono" />
          </Field>
          <Field label="Description" hint="Optional. Left empty, it lists the tools.">
            <Input value={description} onChange={(e) => setDescription(e.target.value)} />
          </Field>
        </>
      )}

      {step === 1 && (
        <div className="space-y-2">
          <p className="text-sm text-muted">Only built in tools can be served for now.</p>
          {tools.map((t) => (
            <label key={t.id} className="flex items-start gap-2 rounded-lg border border-line p-3 text-sm">
              <input type="checkbox" className="mt-0.5 accent-brand" checked={picked.includes(t.id)} onChange={() => toggle(t.id)} />
              <span>
                <span className="font-mono">{t.name}</span>
                <span className="block text-xs text-muted">{t.description}</span>
              </span>
            </label>
          ))}
          {tools.length === 0 && <p className="text-sm text-muted">No built in tools found.</p>}
        </div>
      )}

      {step === 2 && (
        <div className="space-y-3 text-sm">
          <dl className="space-y-2">
            <div className="flex justify-between gap-3">
              <dt className="text-muted">Name</dt>
              <dd className="font-mono">{name}</dd>
            </div>
            <div className="flex justify-between gap-3">
              <dt className="text-muted">Tools</dt>
              <dd className="text-right font-mono">
                {tools.filter((t) => picked.includes(t.id)).map((t) => t.name).join(", ")}
              </dd>
            </div>
            <div className="flex justify-between gap-3">
              <dt className="text-muted">Transport</dt>
              <dd>Streamable HTTP on a free local port</dd>
            </div>
          </dl>
          <label className="flex items-center gap-2">
            <input type="checkbox" className="accent-brand" checked={startNow} onChange={(e) => setStartNow(e.target.checked)} />
            Start the server right after creating it
          </label>
        </div>
      )}

      {error && <p className="text-sm text-danger">{error}</p>}
    </Modal>
  );
}

/* ---------- Inspector: details, health, tools and test call ---------- */

function ServerInspector({
  server,
  onClose,
  onSaved,
  onDeleted,
}: {
  server: McpServer;
  onClose: () => void;
  onSaved: (s: McpServer) => void;
  onDeleted: (id: string) => void;
}) {
  const [tools, setTools] = useState<McpTool[]>([]);
  const [busy, setBusy] = useState("");
  const [message, setMessage] = useState("");
  const [testTool, setTestTool] = useState<Tool | null>(null);
  const [confirmDelete, setConfirmDelete] = useState(false);

  useEffect(() => {
    apiGet<McpTool[]>(`/mcp/servers/${server.id}/tools`)
      .then(setTools)
      .catch((e) => setMessage((e as Error).message));
  }, [server.id]);

  /** Runs one action, shows "busy" on its button and any error below. */
  async function act(label: string, fn: () => Promise<void>) {
    setBusy(label);
    setMessage("");
    try {
      await fn();
    } catch (e) {
      setMessage((e as Error).message);
    } finally {
      setBusy("");
    }
  }

  const check = () =>
    act("check", async () => {
      const s = await apiPost<McpServer>(`/mcp/servers/${server.id}/check`, {});
      onSaved(s);
      setMessage(s.status === "online" ? `Online with ${s.tool_count} tools.` : `Offline: ${s.last_error ?? "no answer"}`);
    });

  const discover = () =>
    act("discover", async () => {
      const r = await apiPost<DiscoverResult>(`/mcp/servers/${server.id}/discover`, {});
      onSaved(r.server);
      setTools(r.tools);
      const parts = [
        r.added.length && `${r.added.length} added`,
        r.updated.length && `${r.updated.length} updated`,
        r.disabled.length && `${r.disabled.length} disabled`,
        r.skipped.length && `${r.skipped.length} skipped (name already used)`,
      ].filter(Boolean);
      setMessage(`Tools saved in the registry: ${parts.join(", ") || "no changes"}.`);
    });

  const startStop = (action: "start" | "stop") =>
    act(action, async () => onSaved(await apiPost<McpServer>(`/mcp/servers/${server.id}/${action}`, {})));

  const toggleEnabled = () =>
    act("enable", async () => onSaved(await apiPatch<McpServer>(`/mcp/servers/${server.id}`, { is_enabled: !server.is_enabled })));

  const remove = () =>
    act("delete", async () => {
      try {
        await apiDelete(`/mcp/servers/${server.id}`);
        onDeleted(server.id);
      } finally {
        setConfirmDelete(false);
      }
    });

  const openTest = (id: string) =>
    act("tool", async () => setTestTool(await apiGet<Tool>(`/tools/${id}`)));

  return (
    <Panel title="Inspector" open onClose={onClose}>
      <div>
        <p className="font-mono font-medium">{server.name}</p>
        <p className="text-sm text-muted">{server.description || "No description"}</p>
      </div>

      <dl className="space-y-2 text-sm">
        <div className="flex justify-between gap-3">
          <dt className="text-muted">Status</dt>
          <dd>
            <Badge tone={STATUS_TONE[server.status] ?? "grey"}>{server.status}</Badge>
          </dd>
        </div>
        <div className="flex justify-between gap-3">
          <dt className="text-muted">Transport</dt>
          <dd>{TRANSPORT_LABEL[server.transport] ?? server.transport}</dd>
        </div>
        {server.transport === "stdio" ? (
          <div>
            <dt className="text-muted">Command</dt>
            <dd className="mt-1 break-all rounded bg-canvas p-2 font-mono text-xs">
              {[server.command, ...server.args].join(" ")}
            </dd>
          </div>
        ) : (
          <div>
            <dt className="text-muted">URL</dt>
            <dd className="mt-1 break-all rounded bg-canvas p-2 font-mono text-xs">{server.url}</dd>
          </div>
        )}
        {(server.env_keys.length > 0 || server.header_keys.length > 0) && (
          <div className="flex justify-between gap-3">
            <dt className="text-muted">Secrets saved</dt>
            <dd className="text-right font-mono text-xs">{[...server.env_keys, ...server.header_keys].join(", ")}</dd>
          </div>
        )}
        {server.is_managed && (
          <div className="flex justify-between gap-3">
            <dt className="text-muted">Process</dt>
            <dd>{server.running ? "running" : "stopped"}</dd>
          </div>
        )}
        <div className="flex justify-between gap-3">
          <dt className="text-muted">Last check</dt>
          <dd>{server.last_health_at ? new Date(server.last_health_at).toLocaleString() : "Never"}</dd>
        </div>
      </dl>
      {server.last_error && server.status !== "online" && (
        <p className="rounded-lg bg-red-50 p-3 text-xs break-words text-danger">{server.last_error}</p>
      )}

      <div className="grid grid-cols-2 gap-2">
        <Button variant="secondary" onClick={check} disabled={!!busy}>
          <HeartPulse size={16} /> {busy === "check" ? "Checking..." : "Check"}
        </Button>
        <Button onClick={discover} disabled={!!busy}>
          <Search size={16} /> {busy === "discover" ? "Discovering..." : "Discover tools"}
        </Button>
        {server.is_managed &&
          (server.running ? (
            <Button variant="secondary" onClick={() => startStop("stop")} disabled={!!busy}>
              <Square size={16} /> Stop
            </Button>
          ) : (
            <Button variant="secondary" onClick={() => startStop("start")} disabled={!!busy}>
              <Play size={16} /> Start
            </Button>
          ))}
        <Button variant="secondary" onClick={toggleEnabled} disabled={!!busy}>
          {server.is_enabled ? "Disable" : "Enable"}
        </Button>
      </div>

      {message && <p className="text-sm text-muted">{message}</p>}

      <div>
        <p className="mb-2 text-sm font-medium">Tools in the registry</p>
        {tools.length === 0 ? (
          <p className="text-sm text-muted">None yet. Click Discover tools.</p>
        ) : (
          <ul className="space-y-1">
            {tools.map((t) => (
              <li key={t.id}>
                <button
                  onClick={() => openTest(t.id)}
                  className={`w-full rounded-lg border px-3 py-2 text-left text-sm hover:bg-canvas ${
                    testTool?.id === t.id ? "border-brand bg-brand-soft" : "border-line"
                  }`}
                >
                  <span className="font-mono">{t.name}</span>
                  {!t.is_enabled && <span className="ml-2 text-xs text-muted">(disabled)</span>}
                  <span className="block text-xs text-muted">{t.description}</span>
                </button>
              </li>
            ))}
          </ul>
        )}
      </div>

      {testTool && <ToolTestPanel key={testTool.id} tool={testTool} />}

      {confirmDelete ? (
        <div className="flex gap-2">
          <Button variant="danger" className="flex-1" onClick={remove}>
            Yes, delete
          </Button>
          <Button variant="secondary" className="flex-1" onClick={() => setConfirmDelete(false)}>
            Cancel
          </Button>
        </div>
      ) : (
        <Button variant="secondary" className="w-full text-danger" onClick={() => setConfirmDelete(true)}>
          <Trash2 size={16} /> Delete server
        </Button>
      )}
    </Panel>
  );
}

/** Shows a tool's inputs and runs it once through the tool executor. */
function ToolTestPanel({ tool }: { tool: Tool }) {
  const props = (tool.input_schema.properties ?? {}) as Record<string, { type?: string }>;
  const example: Record<string, unknown> = {};
  for (const [k, p] of Object.entries(props)) example[k] = p.type === "number" || p.type === "integer" ? 0 : "";

  const [args, setArgs] = useState(pretty(example));
  const [running, setRunning] = useState(false);
  const [result, setResult] = useState<ToolRunResult | null>(null);
  const [error, setError] = useState("");

  async function run() {
    setError("");
    setResult(null);
    let parsed: Record<string, unknown>;
    try {
      parsed = JSON.parse(args);
    } catch {
      return setError("The arguments are not valid JSON.");
    }
    setRunning(true);
    try {
      setResult(await apiPost<ToolRunResult>(`/tools/${tool.id}/run`, { arguments: parsed }));
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setRunning(false);
    }
  }

  return (
    <div className="space-y-2 rounded-lg border border-line p-3">
      <p className="text-sm font-medium">
        Test call: <span className="font-mono">{tool.name}</span>
      </p>
      <details className="text-xs">
        <summary className="cursor-pointer text-muted">Input schema</summary>
        <pre className="mt-1 max-h-40 overflow-auto rounded bg-canvas p-2 font-mono">{pretty(tool.input_schema)}</pre>
      </details>
      <TextArea value={args} onChange={(e) => setArgs(e.target.value)} className="min-h-20 font-mono text-xs" spellCheck={false} />
      <Button className="w-full" onClick={run} disabled={running || !tool.is_enabled}>
        <Play size={16} /> {running ? "Running..." : "Run tool"}
      </Button>
      {result && (
        <div className="space-y-1 text-sm">
          <div className="flex items-center justify-between">
            <Badge tone={result.ok ? "green" : "red"}>{result.ok ? "succeeded" : "failed"}</Badge>
            <span className="text-muted">{result.latency_ms} ms</span>
          </div>
          <pre className="max-h-40 overflow-auto rounded bg-canvas p-2 font-mono text-xs whitespace-pre-wrap">
            {result.ok ? pretty(result.output) : result.error}
          </pre>
        </div>
      )}
      {error && <p className="text-sm text-danger">{error}</p>}
    </div>
  );
}
