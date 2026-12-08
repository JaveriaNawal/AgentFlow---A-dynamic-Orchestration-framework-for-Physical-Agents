import { useEffect, useState } from "react";
import { Pencil, Play, Plus, RefreshCw, Trash2 } from "lucide-react";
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
  type BuiltinTool,
  type Tool,
  type ToolCreate,
  type ToolRunResult,
} from "../lib/api";

const SOURCE_TONE: Record<string, Tone> = { builtin: "blue", http: "amber", mcp: "green" };
const pretty = (value: unknown) => JSON.stringify(value, null, 2);

/** Example arguments from a tool's input schema, so the test box is easy to fill. */
function exampleArguments(schema: Record<string, unknown>): string {
  const props = (schema.properties ?? {}) as Record<string, { type?: string; default?: unknown }>;
  const example: Record<string, unknown> = {};
  for (const [name, p] of Object.entries(props)) {
    if (p.default !== undefined) example[name] = p.default;
    else if (p.type === "number" || p.type === "integer") example[name] = 0;
    else if (p.type === "boolean") example[name] = false;
    else example[name] = "";
  }
  return pretty(example);
}

export default function ToolsPage() {
  const [tools, setTools] = useState<Tool[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [selected, setSelected] = useState<Tool | null>(null);
  const [createOpen, setCreateOpen] = useState(false);
  const [editing, setEditing] = useState<Tool | null>(null);

  async function load() {
    setLoading(true);
    setError("");
    try {
      setTools(await apiGet<Tool[]>("/tools"));
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    load();
  }, []);

  const replaceTool = (t: Tool) => {
    setTools((list) => list.map((x) => (x.id === t.id ? t : x)));
    setSelected(t);
  };

  const columns: Column<Tool>[] = [
    {
      header: "Tool",
      render: (t) => (
        <div>
          <p className="font-mono font-medium">{t.name}</p>
          <p className="max-w-sm truncate text-xs text-muted">{t.description}</p>
        </div>
      ),
    },
    { header: "Source", render: (t) => <Badge tone={SOURCE_TONE[t.source] ?? "grey"}>{t.source}</Badge> },
    { header: "Inputs", render: (t) => Object.keys((t.input_schema.properties ?? {}) as object).length },
    { header: "Timeout", render: (t) => `${t.timeout_seconds} s` },
    { header: "Used by", render: (t) => (t.agents.length === 1 ? "1 agent" : `${t.agents.length} agents`) },
    {
      header: "Status",
      render: (t) => <Badge tone={t.is_enabled ? "green" : "grey"}>{t.is_enabled ? "enabled" : "disabled"}</Badge>,
    },
  ];

  return (
    <div>
      <PageHeader
        description="Functions and services that agents can call, with their inputs and time limit."
        actions={
          <>
            <Button variant="secondary" onClick={load}>
              <RefreshCw size={16} /> Refresh
            </Button>
            <Button onClick={() => setCreateOpen(true)}>
              <Plus size={16} /> Add tool
            </Button>
          </>
        }
      />

      {error && <p className="mb-4 rounded-lg bg-red-50 px-4 py-3 text-sm text-danger">{error}</p>}

      <div className="mb-6 grid gap-4 sm:grid-cols-3">
        <StatCard label="Tools" value={tools.length} />
        <StatCard label="Enabled" value={tools.filter((t) => t.is_enabled).length} />
        <StatCard label="From MCP servers" value={tools.filter((t) => t.source === "mcp").length} />
      </div>

      <div className="flex flex-col gap-6 lg:flex-row lg:items-start">
        <Card title="Tool registry" className="min-w-0 flex-1">
          {loading ? (
            <p className="py-8 text-center text-sm text-muted">Loading tools...</p>
          ) : (
            <Table
              columns={columns}
              rows={tools}
              rowKey={(t) => t.id}
              onRowClick={setSelected}
              selectedKey={selected?.id}
              empty="No tools yet. Click Add tool or run python -m scripts.seed_tools in the backend folder."
            />
          )}
        </Card>

        {selected && (
          <ToolInspector
            key={selected.id}
            tool={selected}
            onClose={() => setSelected(null)}
            onSaved={replaceTool}
            onEdit={() => setEditing(selected)}
            onDeleted={(id) => {
              setTools((list) => list.filter((x) => x.id !== id));
              setSelected(null);
            }}
          />
        )}
      </div>

      <EditToolModal
        tool={editing}
        onClose={() => setEditing(null)}
        onSaved={(t) => {
          replaceTool(t);
          setEditing(null);
        }}
      />
      <CreateToolModal
        open={createOpen}
        onClose={() => setCreateOpen(false)}
        onCreated={(t) => {
          setTools((list) => [...list, t]);
          setSelected(t);
          setCreateOpen(false);
        }}
      />
    </div>
  );
}

/* ---------- Add tool form ---------- */

const EMPTY_SCHEMA = pretty({ type: "object", properties: {}, required: [] });

const EMPTY_FORM = {
  name: "",
  description: "",
  source: "builtin" as "builtin" | "http",
  fn: "",
  url: "",
  method: "POST",
  schema: EMPTY_SCHEMA,
  timeout: "30",
};

function CreateToolModal({
  open,
  onClose,
  onCreated,
}: {
  open: boolean;
  onClose: () => void;
  onCreated: (t: Tool) => void;
}) {
  const [form, setForm] = useState(EMPTY_FORM);
  const [builtins, setBuiltins] = useState<BuiltinTool[]>([]);
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (open && builtins.length === 0) {
      apiGet<BuiltinTool[]>("/tools/builtins")
        .then(setBuiltins)
        .catch((e) => setError((e as Error).message));
    }
  }, [open, builtins.length]);

  const set = (field: keyof typeof EMPTY_FORM) => (e: { target: { value: string } }) =>
    setForm((f) => ({ ...f, [field]: e.target.value }));

  /** Choosing a built in function fills in its description and inputs. */
  function chooseFunction(name: string) {
    const b = builtins.find((x) => x.name === name);
    setForm((f) => ({
      ...f,
      fn: name,
      name: f.name || name,
      description: b ? b.description : f.description,
      schema: b ? pretty(b.input_schema) : f.schema,
    }));
  }

  function close() {
    setForm(EMPTY_FORM);
    setError("");
    onClose();
  }

  async function submit() {
    setError("");
    let schema: Record<string, unknown>;
    try {
      schema = JSON.parse(form.schema);
    } catch {
      return setError("The inputs box is not valid JSON. Check the commas and quotes.");
    }
    if (form.source === "builtin" && !form.fn) return setError("Choose a built in function.");
    if (form.source === "http" && !/^https?:\/\//.test(form.url)) return setError("The URL must start with http:// or https://");

    const body: ToolCreate = {
      name: form.name.trim(),
      description: form.description.trim(),
      source: form.source,
      input_schema: schema,
      config: form.source === "builtin" ? { function: form.fn } : { url: form.url.trim(), method: form.method },
      timeout_seconds: Number(form.timeout),
      is_enabled: true,
    };

    setSaving(true);
    try {
      const created = await apiPost<Tool>("/tools", body);
      setForm(EMPTY_FORM);
      onCreated(created);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setSaving(false);
    }
  }

  return (
    <Modal
      title="Add tool"
      open={open}
      onClose={close}
      footer={
        <>
          <Button variant="secondary" onClick={close}>
            Cancel
          </Button>
          <Button onClick={submit} disabled={saving}>
            {saving ? "Adding..." : "Add tool"}
          </Button>
        </>
      }
    >
      <Field label="Source" hint="Built in tools are Python functions in the backend. HTTP tools call a web address.">
        <Select value={form.source} onChange={set("source")}>
          <option value="builtin">builtin</option>
          <option value="http">http</option>
        </Select>
      </Field>

      {form.source === "builtin" ? (
        <Field label="Built in function">
          <Select value={form.fn} onChange={(e) => chooseFunction(e.target.value)}>
            <option value="">Choose a function</option>
            {builtins.map((b) => (
              <option key={b.name} value={b.name}>
                {b.name}
              </option>
            ))}
          </Select>
        </Field>
      ) : (
        <div className="grid gap-4 sm:grid-cols-[1fr_7rem]">
          <Field label="URL">
            <Input value={form.url} onChange={set("url")} placeholder="https://example.com/api/order" />
          </Field>
          <Field label="Method">
            <Select value={form.method} onChange={set("method")}>
              <option>POST</option>
              <option>GET</option>
            </Select>
          </Field>
        </div>
      )}

      <Field label="Name" hint="Letters, digits, _ and -. Starts with a letter. The model sees this name.">
        <Input value={form.name} onChange={set("name")} placeholder="calculator" className="font-mono" />
      </Field>
      <Field label="Description" hint="Tell the model when to use this tool. At least 5 characters.">
        <Input value={form.description} onChange={set("description")} />
      </Field>
      <Field label="Inputs (JSON Schema)" hint='Must have "type": "object" and a "properties" map.'>
        <TextArea value={form.schema} onChange={set("schema")} className="min-h-40 font-mono text-xs" spellCheck={false} />
      </Field>
      <Field label="Timeout in seconds" hint="1 to 300. The tool is stopped after this time.">
        <Input type="number" min="1" max="300" value={form.timeout} onChange={set("timeout")} />
      </Field>
      {error && <p className="text-sm text-danger">{error}</p>}
    </Modal>
  );
}

/* ---------- Edit tool form ---------- */

function EditToolModal({ tool, onClose, onSaved }: { tool: Tool | null; onClose: () => void; onSaved: (t: Tool) => void }) {
  const [description, setDescription] = useState("");
  const [schema, setSchema] = useState("");
  const [timeout, setTimeoutSeconds] = useState("");
  const [url, setUrl] = useState("");
  const [method, setMethod] = useState("POST");
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (!tool) return;
    setDescription(tool.description);
    setSchema(pretty(tool.input_schema));
    setTimeoutSeconds(String(tool.timeout_seconds));
    setUrl(String(tool.config.url ?? ""));
    setMethod(String(tool.config.method ?? "POST"));
    setError("");
  }, [tool]);

  if (!tool) return null;
  // MCP tools get their inputs from their server, and Discover tools would overwrite a change here.
  const fromServer = tool.source === "mcp";

  async function save() {
    if (!tool) return;
    setError("");
    if (description.trim().length < 5) return setError("The description needs at least 5 characters.");
    const seconds = Number(timeout);
    if (!Number.isInteger(seconds) || seconds < 1 || seconds > 300) return setError("The timeout must be a whole number from 1 to 300.");

    const body: Record<string, unknown> = {};
    if (description.trim() !== tool.description) body.description = description.trim();
    if (seconds !== tool.timeout_seconds) body.timeout_seconds = seconds;
    if (!fromServer) {
      let parsed: Record<string, unknown>;
      try {
        parsed = JSON.parse(schema);
      } catch {
        return setError("The inputs box is not valid JSON. Check the commas and quotes.");
      }
      if (JSON.stringify(parsed) !== JSON.stringify(tool.input_schema)) body.input_schema = parsed;
    }
    if (tool.source === "http") {
      if (!/^https?:\/\//.test(url.trim())) return setError("The URL must start with http:// or https://");
      if (url.trim() !== tool.config.url || method !== (tool.config.method ?? "POST"))
        body.config = { ...tool.config, url: url.trim(), method };
    }
    if (Object.keys(body).length === 0) return onClose();

    setSaving(true);
    try {
      onSaved(await apiPatch<Tool>(`/tools/${tool.id}`, body));
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setSaving(false);
    }
  }

  return (
    <Modal
      title={`Edit ${tool.name}`}
      open
      onClose={onClose}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button onClick={save} disabled={saving}>
            {saving ? "Saving..." : "Save changes"}
          </Button>
        </>
      }
    >
      <p className="text-sm text-muted">
        The name and source cannot change, because agents and runs refer to them. Make a new tool for a new name.
      </p>
      <Field label="Description" hint="Tell the model when to use this tool.">
        <TextArea value={description} onChange={(e) => setDescription(e.target.value)} />
      </Field>
      {tool.source === "http" && (
        <div className="grid gap-4 sm:grid-cols-[1fr_7rem]">
          <Field label="URL">
            <Input value={url} onChange={(e) => setUrl(e.target.value)} />
          </Field>
          <Field label="Method">
            <Select value={method} onChange={(e) => setMethod(e.target.value)}>
              <option>POST</option>
              <option>GET</option>
            </Select>
          </Field>
        </div>
      )}
      {fromServer ? (
        <p className="rounded-lg bg-canvas p-3 text-xs text-muted">
          The inputs of this tool come from its MCP server. To change them, change the server and click Discover tools.
        </p>
      ) : (
        <Field label="Inputs (JSON Schema)" hint='Must have "type": "object" and a "properties" map.'>
          <TextArea value={schema} onChange={(e) => setSchema(e.target.value)} className="min-h-40 font-mono text-xs" spellCheck={false} />
        </Field>
      )}
      <Field label="Timeout in seconds" hint="1 to 300.">
        <Input type="number" min="1" max="300" value={timeout} onChange={(e) => setTimeoutSeconds(e.target.value)} />
      </Field>
      {error && <p className="text-sm text-danger">{error}</p>}
    </Modal>
  );
}

/* ---------- Inspector: details, test run, enable and delete ---------- */

function ToolInspector({
  tool,
  onClose,
  onSaved,
  onEdit,
  onDeleted,
}: {
  tool: Tool;
  onClose: () => void;
  onSaved: (t: Tool) => void;
  onEdit: () => void;
  onDeleted: (id: string) => void;
}) {
  const [args, setArgs] = useState(() => exampleArguments(tool.input_schema));
  const [running, setRunning] = useState(false);
  const [result, setResult] = useState<ToolRunResult | null>(null);
  const [message, setMessage] = useState("");
  const [confirmDelete, setConfirmDelete] = useState(false);

  async function toggleEnabled() {
    setMessage("");
    try {
      onSaved(await apiPatch<Tool>(`/tools/${tool.id}`, { is_enabled: !tool.is_enabled }));
    } catch (e) {
      setMessage((e as Error).message);
    }
  }

  async function run() {
    setMessage("");
    setResult(null);
    let parsed: Record<string, unknown>;
    try {
      parsed = JSON.parse(args);
    } catch {
      return setMessage("The arguments are not valid JSON.");
    }
    setRunning(true);
    try {
      setResult(await apiPost<ToolRunResult>(`/tools/${tool.id}/run`, { arguments: parsed }));
    } catch (e) {
      setMessage((e as Error).message);
    } finally {
      setRunning(false);
    }
  }

  async function remove() {
    try {
      await apiDelete(`/tools/${tool.id}`);
      onDeleted(tool.id);
    } catch (e) {
      setMessage((e as Error).message);
      setConfirmDelete(false);
    }
  }

  return (
    <Panel title="Inspector" open onClose={onClose}>
      <div>
        <p className="font-mono font-medium">{tool.name}</p>
        <p className="text-sm text-muted">{tool.description}</p>
      </div>

      <dl className="space-y-2 text-sm">
        <div className="flex justify-between gap-3">
          <dt className="text-muted">Source</dt>
          <dd>
            <Badge tone={SOURCE_TONE[tool.source] ?? "grey"}>{tool.source}</Badge>
          </dd>
        </div>
        <div className="flex justify-between gap-3">
          <dt className="text-muted">Timeout</dt>
          <dd>{tool.timeout_seconds} s</dd>
        </div>
        <div className="flex justify-between gap-3">
          <dt className="text-muted">Used by</dt>
          <dd className="text-right">{tool.agents.length ? tool.agents.map((a) => a.name).join(", ") : "No agent yet"}</dd>
        </div>
      </dl>

      <div>
        <p className="mb-1 text-sm font-medium">Inputs</p>
        <pre className="max-h-48 overflow-auto rounded-lg bg-canvas p-3 font-mono text-xs">{pretty(tool.input_schema)}</pre>
      </div>

      <div className="space-y-2 rounded-lg border border-line p-3">
        <p className="text-sm font-medium">Run a test</p>
        <TextArea value={args} onChange={(e) => setArgs(e.target.value)} className="min-h-24 font-mono text-xs" spellCheck={false} />
        <Button className="w-full" onClick={run} disabled={running || !tool.is_enabled}>
          <Play size={16} /> {running ? "Running..." : tool.is_enabled ? "Run tool" : "Enable the tool to run it"}
        </Button>
        {result && (
          <div className="space-y-1 text-sm">
            <div className="flex items-center justify-between">
              <Badge tone={result.ok ? "green" : "red"}>{result.ok ? "succeeded" : "failed"}</Badge>
              <span className="text-muted">{result.latency_ms} ms</span>
            </div>
            <pre className="max-h-48 overflow-auto rounded-lg bg-canvas p-3 font-mono text-xs whitespace-pre-wrap">
              {result.ok ? pretty(result.output) : result.error}
            </pre>
          </div>
        )}
      </div>

      <Button variant="secondary" className="w-full" onClick={onEdit}>
        <Pencil size={16} /> Edit tool
      </Button>
      <Button variant="secondary" className="w-full" onClick={toggleEnabled}>
        {tool.is_enabled ? "Disable tool" : "Enable tool"}
      </Button>

      {message && <p className="text-sm text-danger">{message}</p>}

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
          <Trash2 size={16} /> Delete tool
        </Button>
      )}
    </Panel>
  );
}
