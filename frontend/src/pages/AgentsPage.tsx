import { useEffect, useState } from "react";
import { Pencil, Plus, RefreshCw, Trash2 } from "lucide-react";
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
  apiPut,
  type Agent,
  type AgentCreate,
  type AgentStatus,
  type AgentTools,
  type LLMModel,
  type Tool,
} from "../lib/api";

const STATUS_TONE: Record<AgentStatus, Tone> = { active: "green", paused: "amber", draft: "grey" };

const EMPTY_FORM = {
  name: "",
  description: "",
  system_prompt: "",
  model_id: "",
  fallback_model_id: "",
  capabilities: "",
  temperature: "",
  max_tokens: "",
  status: "active" as AgentStatus,
};

export default function AgentsPage() {
  const [agents, setAgents] = useState<Agent[]>([]);
  const [models, setModels] = useState<LLMModel[]>([]);
  const [tools, setTools] = useState<Tool[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [selected, setSelected] = useState<Agent | null>(null);
  const [createOpen, setCreateOpen] = useState(false);
  const [editing, setEditing] = useState<Agent | null>(null);

  async function load() {
    setLoading(true);
    setError("");
    try {
      const [a, m, t] = await Promise.all([
        apiGet<Agent[]>("/agents"),
        apiGet<LLMModel[]>("/registry/models"),
        apiGet<Tool[]>("/tools"),
      ]);
      setAgents(a);
      setModels(m);
      setTools(t);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    load();
  }, []);

  const replaceAgent = (a: Agent) => {
    setAgents((list) => list.map((x) => (x.id === a.id ? a : x)));
    setSelected(a);
  };

  const columns: Column<Agent>[] = [
    {
      header: "Agent",
      render: (a) => (
        <div>
          <p className="font-medium">{a.name}</p>
          <p className="max-w-xs truncate text-xs text-muted">{a.description || "No description"}</p>
        </div>
      ),
    },
    { header: "Model", render: (a) => a.model.display_name },
    { header: "Fallback", render: (a) => a.fallback_model?.display_name ?? <span className="text-muted">None</span> },
    {
      header: "Capabilities",
      render: (a) => (
        <div className="flex flex-wrap gap-1">
          {a.capabilities.map((c) => (
            <Badge key={c} tone="blue">
              {c}
            </Badge>
          ))}
        </div>
      ),
    },
    { header: "Tools", render: (a) => a.tool_count },
    { header: "Status", render: (a) => <Badge tone={STATUS_TONE[a.status] ?? "grey"}>{a.status}</Badge> },
  ];

  return (
    <div>
      <PageHeader
        description="Specialized agents with their model, fallback model, capabilities and tools."
        actions={
          <>
            <Button variant="secondary" onClick={load}>
              <RefreshCw size={16} /> Refresh
            </Button>
            <Button onClick={() => setCreateOpen(true)} disabled={models.length === 0}>
              <Plus size={16} /> Create agent
            </Button>
          </>
        }
      />

      {error && <p className="mb-4 rounded-lg bg-red-50 px-4 py-3 text-sm text-danger">{error}</p>}

      <div className="mb-6 grid gap-4 sm:grid-cols-3">
        <StatCard label="Agents" value={agents.length} />
        <StatCard label="Active" value={agents.filter((a) => a.status === "active").length} />
        <StatCard label="Tools available" value={tools.length} />
      </div>

      <div className="flex flex-col gap-6 lg:flex-row lg:items-start">
        <Card title="Agent registry" className="min-w-0 flex-1">
          {loading ? (
            <p className="py-8 text-center text-sm text-muted">Loading agents...</p>
          ) : (
            <Table
              columns={columns}
              rows={agents}
              rowKey={(a) => a.id}
              onRowClick={setSelected}
              selectedKey={selected?.id}
              empty="No agents yet. Click Create agent to add the first one."
            />
          )}
        </Card>

        {selected && (
          <AgentInspector
            key={selected.id}
            agent={selected}
            tools={tools}
            onClose={() => setSelected(null)}
            onSaved={replaceAgent}
            onEdit={() => setEditing(selected)}
            onDeleted={(id) => {
              setAgents((list) => list.filter((x) => x.id !== id));
              setSelected(null);
            }}
          />
        )}
      </div>

      <AgentFormModal
        open={createOpen || editing !== null}
        agent={editing}
        models={models}
        onClose={() => {
          setCreateOpen(false);
          setEditing(null);
        }}
        onSaved={(a, created) => {
          if (created) {
            setAgents((list) => [...list, a]);
            setSelected(a);
          } else {
            replaceAgent(a);
          }
          setCreateOpen(false);
          setEditing(null);
        }}
      />
    </div>
  );
}

/* ---------- Create and edit agent form ---------- */

type FormProps = {
  open: boolean;
  /** The agent to edit, or null to create a new one. */
  agent: Agent | null;
  models: LLMModel[];
  onClose: () => void;
  onSaved: (a: Agent, created: boolean) => void;
};

/** The form fields filled from an existing agent. */
function formFrom(a: Agent): typeof EMPTY_FORM {
  return {
    name: a.name,
    description: a.description,
    system_prompt: a.system_prompt,
    model_id: a.model.id,
    fallback_model_id: a.fallback_model?.id ?? "",
    capabilities: a.capabilities.join(", "),
    temperature: a.temperature === null ? "" : String(a.temperature),
    max_tokens: a.max_tokens === null ? "" : String(a.max_tokens),
    status: a.status,
  };
}

function AgentFormModal({ open, agent, models, onClose, onSaved }: FormProps) {
  const [form, setForm] = useState(EMPTY_FORM);
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);
  const editing = agent !== null;
  // Keep the agent's current models in the lists even if they were disabled later.
  const enabledModels = models.filter(
    (m) => m.is_enabled || m.id === agent?.model.id || m.id === agent?.fallback_model?.id,
  );

  useEffect(() => {
    if (open) {
      setForm(agent ? formFrom(agent) : EMPTY_FORM);
      setError("");
    }
  }, [open, agent]);

  const set = (field: keyof typeof EMPTY_FORM) => (e: { target: { value: string } }) =>
    setForm((f) => ({ ...f, [field]: e.target.value }));

  function close() {
    setForm(EMPTY_FORM);
    setError("");
    onClose();
  }

  async function submit() {
    setError("");
    if (form.name.trim().length < 2) return setError("Name needs at least 2 characters.");
    if (!form.model_id) return setError("Choose a main model.");
    if (form.fallback_model_id && form.fallback_model_id === form.model_id)
      return setError("The fallback model must be different from the main model.");

    const body: AgentCreate = {
      name: form.name.trim(),
      description: form.description.trim(),
      system_prompt: form.system_prompt.trim(),
      model_id: form.model_id,
      fallback_model_id: form.fallback_model_id || null,
      capabilities: form.capabilities.split(",").map((c) => c.trim()).filter(Boolean),
      temperature: form.temperature === "" ? null : Number(form.temperature),
      max_tokens: form.max_tokens === "" ? null : Number(form.max_tokens),
      status: form.status,
    };

    setSaving(true);
    try {
      const saved = editing ? await apiPatch<Agent>(`/agents/${agent.id}`, body) : await apiPost<Agent>("/agents", body);
      setForm(EMPTY_FORM);
      onSaved(saved, !editing);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setSaving(false);
    }
  }

  return (
    <Modal
      title={editing ? `Edit ${agent.name}` : "Create agent"}
      open={open}
      onClose={close}
      footer={
        <>
          <Button variant="secondary" onClick={close}>
            Cancel
          </Button>
          <Button onClick={submit} disabled={saving}>
            {saving ? "Saving..." : editing ? "Save changes" : "Create agent"}
          </Button>
        </>
      }
    >
      <Field label="Name">
        <Input value={form.name} onChange={set("name")} placeholder="Code Reviewer" />
      </Field>
      <Field label="Description" hint="One line about what this agent does. The planner reads it.">
        <Input value={form.description} onChange={set("description")} placeholder="Reviews code and points out bugs" />
      </Field>
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Main model">
          <Select value={form.model_id} onChange={set("model_id")}>
            <option value="">Choose a model</option>
            {enabledModels.map((m) => (
              <option key={m.id} value={m.id}>
                {m.display_name}
              </option>
            ))}
          </Select>
        </Field>
        <Field label="Fallback model" hint="Used when the main model fails.">
          <Select value={form.fallback_model_id} onChange={set("fallback_model_id")}>
            <option value="">None</option>
            {enabledModels
              .filter((m) => m.id !== form.model_id)
              .map((m) => (
                <option key={m.id} value={m.id}>
                  {m.display_name}
                </option>
              ))}
          </Select>
        </Field>
      </div>
      <Field label="Capabilities" hint="Separate with commas, for example: coding, review">
        <Input value={form.capabilities} onChange={set("capabilities")} placeholder="coding, review" />
      </Field>
      <div className="grid gap-4 sm:grid-cols-3">
        <Field label="Temperature" hint="Empty uses the model default.">
          <Input type="number" step="0.1" min="0" max="2" value={form.temperature} onChange={set("temperature")} />
        </Field>
        <Field label="Max tokens" hint="Empty uses the model default.">
          <Input type="number" min="1" value={form.max_tokens} onChange={set("max_tokens")} />
        </Field>
        <Field label="Status">
          <Select value={form.status} onChange={set("status")}>
            <option value="active">active</option>
            <option value="paused">paused</option>
            <option value="draft">draft</option>
          </Select>
        </Field>
      </div>
      <Field label="System prompt" hint="The instructions this agent always follows.">
        <TextArea value={form.system_prompt} onChange={set("system_prompt")} placeholder="You are a careful code reviewer..." />
      </Field>
      {error && <p className="text-sm text-danger">{error}</p>}
    </Modal>
  );
}

/* ---------- Inspector: status, tools and delete ---------- */

type InspectorProps = {
  agent: Agent;
  tools: Tool[];
  onClose: () => void;
  onSaved: (a: Agent) => void;
  onEdit: () => void;
  onDeleted: (id: string) => void;
};

function AgentInspector({ agent, tools, onClose, onSaved, onEdit, onDeleted }: InspectorProps) {
  const [toolIds, setToolIds] = useState<string[]>([]);
  const [message, setMessage] = useState("");
  const [confirmDelete, setConfirmDelete] = useState(false);

  useEffect(() => {
    apiGet<AgentTools>(`/agents/${agent.id}/tools`)
      .then((r) => setToolIds(r.tools.map((t) => t.id)))
      .catch((e) => setMessage((e as Error).message));
  }, [agent.id]);

  async function changeStatus(status: string) {
    setMessage("");
    try {
      onSaved(await apiPatch<Agent>(`/agents/${agent.id}`, { status }));
    } catch (e) {
      setMessage((e as Error).message);
    }
  }

  async function saveTools() {
    setMessage("");
    try {
      const r = await apiPut<AgentTools>(`/agents/${agent.id}/tools`, { tool_ids: toolIds });
      onSaved({ ...agent, tool_count: r.tools.length });
      setMessage("Tools saved.");
    } catch (e) {
      setMessage((e as Error).message);
    }
  }

  async function remove() {
    try {
      await apiDelete(`/agents/${agent.id}`);
      onDeleted(agent.id);
    } catch (e) {
      setMessage((e as Error).message);
      setConfirmDelete(false);
    }
  }

  const toggle = (id: string) =>
    setToolIds((ids) => (ids.includes(id) ? ids.filter((x) => x !== id) : [...ids, id]));

  return (
    <Panel title="Inspector" open onClose={onClose}>
      <div>
        <p className="font-medium">{agent.name}</p>
        <p className="text-sm text-muted">{agent.description || "No description"}</p>
      </div>

      <Button variant="secondary" className="w-full" onClick={onEdit}>
        <Pencil size={16} /> Edit agent
      </Button>

      <dl className="space-y-2 text-sm">
        <div className="flex justify-between gap-3">
          <dt className="text-muted">Main model</dt>
          <dd className="text-right">{agent.model.display_name}</dd>
        </div>
        <div className="flex justify-between gap-3">
          <dt className="text-muted">Fallback model</dt>
          <dd className="text-right">{agent.fallback_model?.display_name ?? "None"}</dd>
        </div>
        <div className="flex justify-between gap-3">
          <dt className="text-muted">Temperature</dt>
          <dd>{agent.temperature ?? "Model default"}</dd>
        </div>
        <div className="flex justify-between gap-3">
          <dt className="text-muted">Max tokens</dt>
          <dd>{agent.max_tokens ?? "Model default"}</dd>
        </div>
      </dl>

      <Field label="Status">
        <Select value={agent.status} onChange={(e) => changeStatus(e.target.value)}>
          <option value="active">active</option>
          <option value="paused">paused</option>
          <option value="draft">draft</option>
        </Select>
      </Field>

      {agent.system_prompt && (
        <div>
          <p className="mb-1 text-sm font-medium">System prompt</p>
          <p className="rounded-lg bg-canvas p-3 text-sm whitespace-pre-wrap">{agent.system_prompt}</p>
        </div>
      )}

      <div>
        <p className="mb-2 text-sm font-medium">Tools this agent may use</p>
        {tools.length === 0 ? (
          <p className="text-sm text-muted">No tools yet.</p>
        ) : (
          <div className="space-y-2">
            {tools.map((t) => (
              <label key={t.id} className="flex items-start gap-2 text-sm">
                <input
                  type="checkbox"
                  className="mt-0.5 accent-brand"
                  checked={toolIds.includes(t.id)}
                  onChange={() => toggle(t.id)}
                />
                <span>
                  <span className="font-mono">{t.name}</span>
                  <span className="block text-xs text-muted">{t.description}</span>
                </span>
              </label>
            ))}
            <Button variant="secondary" className="w-full" onClick={saveTools}>
              Save tools
            </Button>
          </div>
        )}
      </div>

      {message && <p className="text-sm text-muted">{message}</p>}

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
          <Trash2 size={16} /> Delete agent
        </Button>
      )}
    </Panel>
  );
}
