import { useCallback, useEffect, useMemo, useState, type DragEvent } from "react";
import {
  addEdge,
  Background,
  Controls,
  MiniMap,
  ReactFlow,
  ReactFlowProvider,
  useEdgesState,
  useNodesState,
  useReactFlow,
  type Connection,
  type Edge,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import { Bot, CheckCircle2, Flag, FilePlus2, MessageSquareText, Play, Save, Trash2 } from "lucide-react";
import { Badge, Button, Card, Field, Input, Select, TextArea } from "../components/ui";
import { AgentsContext, NODE_TYPES, type CanvasData, type CanvasNode } from "../components/workflow/WorkflowNodes";
import {
  apiDelete,
  apiGet,
  apiPatch,
  apiPost,
  type Agent,
  type Run,
  type Workflow,
  type WorkflowCheck,
  type WorkflowGraph,
  type WorkflowNodeType,
} from "../lib/api";

const DRAG_TYPE = "application/agentflow-node";

/** A new workflow starts with the request on the left and the answer on the right. */
function starterNodes(): CanvasNode[] {
  return [
    { id: "in", type: "input", position: { x: 0, y: 150 }, data: { label: "User Query" } },
    { id: "out", type: "output", position: { x: 640, y: 150 }, data: { label: "Answer" } },
  ];
}

/** The canvas as the backend wants it: only id, type, position and the saved data fields. */
function toGraph(nodes: CanvasNode[], edges: Edge[]): WorkflowGraph {
  return {
    nodes: nodes.map((n) => {
      const data: CanvasData = {};
      if (n.data.label) data.label = n.data.label;
      if (n.data.agent_id) data.agent_id = n.data.agent_id;
      if (n.data.instruction) data.instruction = n.data.instruction;
      return {
        id: n.id,
        type: n.type as WorkflowNodeType,
        position: { x: Math.round(n.position.x), y: Math.round(n.position.y) },
        data,
      };
    }),
    edges: edges.map((e) => ({ id: e.id, source: e.source, target: e.target })),
  };
}

const PALETTE: { type: WorkflowNodeType; label: string; hint: string; icon: typeof Bot }[] = [
  { type: "input", label: "Trigger: User Query", hint: "Where the request enters", icon: MessageSquareText },
  { type: "agent", label: "Invoke Agent", hint: "One agent does one step", icon: Bot },
  { type: "output", label: "Final Response", hint: "Where the answer comes out", icon: Flag },
];
const COMING_SOON = ["Tool Invocation", "MCP Tool", "Condition / Branch", "Knowledge (RAG)", "Physical Invocable"];

export default function WorkflowPage() {
  return (
    <ReactFlowProvider>
      <WorkflowEditor />
    </ReactFlowProvider>
  );
}

function WorkflowEditor() {
  const { screenToFlowPosition, fitView } = useReactFlow();
  const [nodes, setNodes, onNodesChange] = useNodesState<CanvasNode>(starterNodes());
  const [edges, setEdges, onEdgesChange] = useEdgesState<Edge>([]);

  const [agents, setAgents] = useState<Agent[]>([]);
  const [workflows, setWorkflows] = useState<Workflow[]>([]);
  const [currentId, setCurrentId] = useState<string | null>(null);
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [savedSnapshot, setSavedSnapshot] = useState("");
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [check, setCheck] = useState<WorkflowCheck | null>(null);
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null);
  const [busy, setBusy] = useState("");
  const [confirmDelete, setConfirmDelete] = useState(false);

  const [request, setRequest] = useState("");
  const [run, setRun] = useState<Run | null>(null);

  const graph = useMemo(() => toGraph(nodes, edges), [nodes, edges]);
  const snapshot = JSON.stringify({ name, description, graph });
  const dirty = snapshot !== savedSnapshot;
  const selected = nodes.find((n) => n.id === selectedId) ?? null;
  const hasInput = nodes.some((n) => n.type === "input");
  const hasOutput = nodes.some((n) => n.type === "output");

  async function loadList() {
    try {
      setWorkflows(await apiGet<Workflow[]>("/workflows"));
    } catch (e) {
      setMessage({ ok: false, text: (e as Error).message });
    }
  }

  useEffect(() => {
    apiGet<Agent[]>("/agents")
      .then(setAgents)
      .catch((e) => setMessage({ ok: false, text: (e as Error).message }));
    loadList();
    setSavedSnapshot(JSON.stringify({ name: "", description: "", graph: toGraph(starterNodes(), []) }));
  }, []);

  function clearRun() {
    setRun(null);
    setNodes((list) => list.map((n) => (n.data.runStatus ? { ...n, data: { ...n.data, runStatus: undefined } } : n)));
  }

  function newWorkflow() {
    const start = starterNodes();
    setCurrentId(null);
    setName("");
    setDescription("");
    setNodes(start);
    setEdges([]);
    setSelectedId(null);
    setCheck(null);
    setRun(null);
    setMessage(null);
    setSavedSnapshot(JSON.stringify({ name: "", description: "", graph: toGraph(start, []) }));
    setTimeout(() => fitView({ padding: 0.2 }), 0);
  }

  async function openWorkflow(id: string) {
    if (!id) return newWorkflow();
    setBusy("load");
    setMessage(null);
    try {
      const w = await apiGet<Workflow>(`/workflows/${id}`);
      const loadedNodes: CanvasNode[] = w.graph.nodes.map((n) => ({ ...n, data: { ...n.data } }));
      const loadedEdges: Edge[] = w.graph.edges.map((e, i) => ({ id: e.id ?? `e${i}`, source: e.source, target: e.target }));
      setCurrentId(w.id);
      setName(w.name);
      setDescription(w.description);
      setNodes(loadedNodes);
      setEdges(loadedEdges);
      setSelectedId(null);
      setRun(null);
      setCheck({ valid: w.valid, problem: w.problem, layers: [], final_node_ids: [] });
      setSavedSnapshot(JSON.stringify({ name: w.name, description: w.description, graph: toGraph(loadedNodes, loadedEdges) }));
      setTimeout(() => fitView({ padding: 0.2 }), 0);
    } catch (e) {
      setMessage({ ok: false, text: (e as Error).message });
    } finally {
      setBusy("");
    }
  }

  /* ---------- Adding and connecting nodes ---------- */

  function addNode(type: WorkflowNodeType, position?: { x: number; y: number }) {
    if (type === "input" && hasInput) return setMessage({ ok: false, text: "A workflow has only one Trigger node." });
    if (type === "output" && hasOutput) return setMessage({ ok: false, text: "A workflow has only one Final Response node." });
    if (type === "agent" && nodes.filter((n) => n.type === "agent").length >= 12)
      return setMessage({ ok: false, text: "A workflow can have at most 12 agent steps." });
    const id = type === "input" ? "in" : type === "output" ? "out" : `agent_${Date.now().toString(36)}${Math.random().toString(36).slice(2, 5)}`;
    const count = nodes.filter((n) => n.type === "agent").length;
    const node: CanvasNode = {
      id,
      type,
      position: position ?? { x: 220 + (count % 2) * 200, y: 40 + count * 110 },
      data: type === "agent" ? { label: "" } : { label: type === "input" ? "User Query" : "Answer" },
    };
    clearRun();
    setNodes((list) => [...list, node]);
    setSelectedId(id);
    setMessage(null);
  }

  function onDragStart(e: DragEvent, type: WorkflowNodeType) {
    e.dataTransfer.setData(DRAG_TYPE, type);
    e.dataTransfer.effectAllowed = "move";
  }

  const onDragOver = useCallback((e: DragEvent) => {
    e.preventDefault();
    e.dataTransfer.dropEffect = "move";
  }, []);

  function onDrop(e: DragEvent) {
    e.preventDefault();
    const type = e.dataTransfer.getData(DRAG_TYPE) as WorkflowNodeType;
    if (!type) return;
    addNode(type, screenToFlowPosition({ x: e.clientX, y: e.clientY }));
  }

  /** Lines may not go into the Trigger, out of the Final Response, or straight from one to the other. */
  function isValidConnection(c: Connection | Edge) {
    const source = nodes.find((n) => n.id === c.source);
    const target = nodes.find((n) => n.id === c.target);
    if (!source || !target || source.id === target.id) return false;
    if (target.type === "input" || source.type === "output") return false;
    if (source.type === "input" && target.type === "output") return false;
    return !edges.some((e) => e.source === c.source && e.target === c.target);
  }

  function onConnect(c: Connection) {
    if (!isValidConnection(c)) return;
    clearRun();
    setEdges((list) => addEdge(c, list));
  }

  /* ---------- Node Inspector ---------- */

  function updateSelected(patch: Partial<CanvasData>) {
    if (!selectedId) return;
    setNodes((list) =>
      list.map((n) => (n.id === selectedId ? { ...n, data: { ...n.data, ...patch, runStatus: undefined } } : n)),
    );
  }

  function deleteSelected() {
    if (!selectedId) return;
    setNodes((list) => list.filter((n) => n.id !== selectedId));
    setEdges((list) => list.filter((e) => e.source !== selectedId && e.target !== selectedId));
    setSelectedId(null);
  }

  /* ---------- Check, save, delete and run ---------- */

  async function runCheck() {
    setBusy("check");
    setMessage(null);
    try {
      setCheck(await apiPost<WorkflowCheck>("/workflows/validate", graph));
    } catch (e) {
      setMessage({ ok: false, text: (e as Error).message });
    } finally {
      setBusy("");
    }
  }

  /** Saves the canvas. Returns the saved workflow, or null when saving failed. */
  async function save(): Promise<Workflow | null> {
    setMessage(null);
    if (name.trim().length < 2) {
      setMessage({ ok: false, text: "Give the workflow a name with at least 2 characters." });
      return null;
    }
    setBusy("save");
    try {
      const body = { name: name.trim(), description: description.trim(), graph };
      const w = currentId
        ? await apiPatch<Workflow>(`/workflows/${currentId}`, body)
        : await apiPost<Workflow>("/workflows", body);
      setCurrentId(w.id);
      setName(w.name);
      setSavedSnapshot(JSON.stringify({ name: w.name, description: body.description, graph }));
      setCheck({ valid: w.valid, problem: w.problem, layers: check?.layers ?? [], final_node_ids: [] });
      setMessage({ ok: true, text: w.valid ? "Saved. The workflow is ready to run." : "Saved as a draft. Fix the problem before running it." });
      await loadList();
      return w;
    } catch (e) {
      setMessage({ ok: false, text: (e as Error).message });
      return null;
    } finally {
      setBusy("");
    }
  }

  async function remove() {
    if (!currentId) return;
    setBusy("delete");
    try {
      await apiDelete(`/workflows/${currentId}`);
      await loadList();
      newWorkflow();
      setMessage({ ok: true, text: "Workflow deleted." });
    } catch (e) {
      setMessage({ ok: false, text: (e as Error).message });
    } finally {
      setBusy("");
      setConfirmDelete(false);
    }
  }

  async function runWorkflow() {
    if (!request.trim()) return;
    clearRun();
    // A run uses the saved version, so unsaved changes are saved first.
    let id = currentId;
    if (dirty || !id) {
      const w = await save();
      if (!w) return;
      if (!w.valid) return;
      id = w.id;
    } else if (check && !check.valid) {
      return setMessage({ ok: false, text: check.problem ?? "Fix the workflow before running it." });
    }
    setBusy("run");
    setMessage(null);
    try {
      const result = await apiPost<Run>(`/workflows/${id}/run`, { request: request.trim() });
      setRun(result);
      // Colour each node from its task step. The task_id of a step is the node id.
      const status: Record<string, "succeeded" | "failed"> = {};
      for (const s of result.steps) {
        const taskId = s.output.task_id;
        if (s.step_type === "task" && typeof taskId === "string") status[taskId] = s.status === "succeeded" ? "succeeded" : "failed";
      }
      const whole = result.status === "succeeded" ? "succeeded" : "failed";
      setNodes((list) =>
        list.map((n) => ({
          ...n,
          data: { ...n.data, runStatus: n.type === "agent" ? status[n.id] : whole },
        })),
      );
    } catch (e) {
      setMessage({ ok: false, text: (e as Error).message });
    } finally {
      setBusy("");
    }
  }

  const activeAgents = agents.filter((a) => a.status === "active" || a.id === selected?.data.agent_id);
  const tasks = (run?.steps ?? []).filter((s) => s.step_type === "task");
  const nodeLabel = (id: string) => {
    const n = nodes.find((x) => x.id === id);
    return n?.data.label || agents.find((a) => a.id === n?.data.agent_id)?.name || id;
  };

  return (
    <AgentsContext.Provider value={agents}>
      <div className="space-y-4">
        {/* ---------- Top bar ---------- */}
        <Card>
          <div className="flex flex-wrap items-end gap-3">
            <div className="w-56">
              <Field label="Saved workflows">
                <Select value={currentId ?? ""} onChange={(e) => openWorkflow(e.target.value)} disabled={busy === "load"}>
                  <option value="">New workflow</option>
                  {workflows.map((w) => (
                    <option key={w.id} value={w.id}>
                      {w.name}
                      {w.valid ? "" : " (draft)"}
                    </option>
                  ))}
                </Select>
              </Field>
            </div>
            <div className="min-w-48 flex-1">
              <Field label="Name">
                <Input value={name} onChange={(e) => setName(e.target.value)} placeholder="Menu prices and total" />
              </Field>
            </div>
            <div className="min-w-48 flex-1">
              <Field label="Description">
                <Input value={description} onChange={(e) => setDescription(e.target.value)} placeholder="Optional" />
              </Field>
            </div>
            <div className="flex flex-wrap gap-2">
              <Button variant="secondary" onClick={newWorkflow}>
                <FilePlus2 size={16} /> New
              </Button>
              <Button variant="secondary" onClick={runCheck} disabled={!!busy}>
                <CheckCircle2 size={16} /> {busy === "check" ? "Checking..." : "Check"}
              </Button>
              <Button onClick={save} disabled={!!busy || (!dirty && !!currentId)}>
                <Save size={16} /> {busy === "save" ? "Saving..." : currentId ? (dirty ? "Save changes" : "Saved") : "Save"}
              </Button>
              {currentId &&
                (confirmDelete ? (
                  <>
                    <Button variant="danger" onClick={remove} disabled={!!busy}>
                      Yes, delete
                    </Button>
                    <Button variant="secondary" onClick={() => setConfirmDelete(false)}>
                      Cancel
                    </Button>
                  </>
                ) : (
                  <Button variant="secondary" className="text-danger" onClick={() => setConfirmDelete(true)}>
                    <Trash2 size={16} /> Delete
                  </Button>
                ))}
            </div>
          </div>

          <div className="mt-3 flex flex-wrap items-center gap-2 text-sm">
            {check &&
              (check.valid ? (
                <Badge tone="green">ready to run</Badge>
              ) : (
                <>
                  <Badge tone="amber">draft</Badge>
                  <span className="text-danger">{check.problem}</span>
                </>
              ))}
            {check?.valid && check.layers.length > 0 && (
              <span className="text-muted">
                Order: {check.layers.map((layer) => layer.map(nodeLabel).join(" + ")).join(" → ")}
              </span>
            )}
            {dirty && <span className="text-muted">Unsaved changes</span>}
            {message && <span className={message.ok ? "text-success" : "text-danger"}>{message.text}</span>}
          </div>
        </Card>

        <div className="flex flex-col gap-4 xl:flex-row">
          {/* ---------- Node palette ---------- */}
          <Card title="Node palette" className="w-full shrink-0 xl:w-56">
            <div className="space-y-2">
              {PALETTE.map((p) => {
                const used = (p.type === "input" && hasInput) || (p.type === "output" && hasOutput);
                return (
                  <button
                    key={p.type}
                    draggable={!used}
                    onDragStart={(e) => onDragStart(e, p.type)}
                    onClick={() => addNode(p.type)}
                    disabled={used}
                    className="flex w-full items-start gap-2 rounded-lg border border-line p-2 text-left hover:bg-canvas disabled:cursor-not-allowed disabled:opacity-50"
                    title={used ? "Already on the canvas" : "Drag onto the canvas or click to add"}
                  >
                    <p.icon size={16} className="mt-0.5 shrink-0 text-success" />
                    <span>
                      <span className="block text-sm font-medium">{p.label}</span>
                      <span className="block text-xs text-muted">{p.hint}</span>
                    </span>
                  </button>
                );
              })}
              <p className="pt-2 text-xs font-medium tracking-wide text-muted uppercase">Coming soon</p>
              {COMING_SOON.map((label) => (
                <p key={label} className="rounded-lg border border-dashed border-line px-2 py-1.5 text-xs text-muted">
                  {label}
                </p>
              ))}
            </div>
          </Card>

          {/* ---------- Canvas ---------- */}
          <div className="h-[600px] min-w-0 flex-1 overflow-hidden rounded-xl border border-line bg-surface">
            <ReactFlow
              nodes={nodes}
              edges={edges}
              nodeTypes={NODE_TYPES}
              onNodesChange={onNodesChange}
              onEdgesChange={onEdgesChange}
              onConnect={onConnect}
              isValidConnection={isValidConnection}
              onNodeClick={(_, node) => setSelectedId(node.id)}
              onPaneClick={() => setSelectedId(null)}
              onNodesDelete={() => setSelectedId(null)}
              onDrop={onDrop}
              onDragOver={onDragOver}
              defaultEdgeOptions={{ animated: true }}
              fitView
            >
              <Background gap={20} />
              <Controls />
              <MiniMap pannable zoomable />
            </ReactFlow>
          </div>

          {/* ---------- Node Inspector ---------- */}
          <Card title="Node Inspector" className="w-full shrink-0 xl:w-80">
            {!selected ? (
              <p className="text-sm text-muted">
                Click a node to change it. Drag from the dot on the right of a node to the dot on the left of the next node
                to connect them. Select a line and press Delete to remove it.
              </p>
            ) : (
              <div className="space-y-4">
                <p className="font-mono text-xs text-muted">
                  {selected.type === "agent" ? "Invoke Agent" : selected.type === "input" ? "Trigger" : "Final Response"} · {selected.id}
                </p>
                <Field label="Label" hint="The name shown on the node.">
                  <Input value={selected.data.label ?? ""} onChange={(e) => updateSelected({ label: e.target.value })} />
                </Field>
                {selected.type === "agent" && (
                  <>
                    <Field label="Agent">
                      <Select value={selected.data.agent_id ?? ""} onChange={(e) => updateSelected({ agent_id: e.target.value || undefined })}>
                        <option value="">Choose an agent</option>
                        {activeAgents.map((a) => (
                          <option key={a.id} value={a.id}>
                            {a.name}
                            {a.status !== "active" ? ` (${a.status})` : ""}
                          </option>
                        ))}
                      </Select>
                    </Field>
                    <Field label="Instruction" hint='What this agent should do in this step. Empty means "Answer the request".'>
                      <TextArea
                        value={selected.data.instruction ?? ""}
                        onChange={(e) => updateSelected({ instruction: e.target.value })}
                        placeholder="Find the prices of the dishes in the request"
                      />
                    </Field>
                    <Button variant="secondary" className="w-full text-danger" onClick={deleteSelected}>
                      <Trash2 size={16} /> Remove this step
                    </Button>
                  </>
                )}
                {selected.type !== "agent" && (
                  <p className="text-xs text-muted">Every workflow needs exactly one Trigger and one Final Response.</p>
                )}
              </div>
            )}
          </Card>
        </div>

        {/* ---------- Run ---------- */}
        <Card title="Test flow">
          <div className="flex items-end gap-2">
            <TextArea
              value={request}
              onChange={(e) => setRequest(e.target.value)}
              placeholder="Type a request, for example: What do 3 biryanis and 2 kheers cost in total?"
              className="min-h-12"
              rows={2}
            />
            <Button onClick={runWorkflow} disabled={!!busy || !request.trim()}>
              <Play size={16} /> {busy === "run" ? "Running..." : "Run"}
            </Button>
          </div>
          {busy === "run" && <p className="mt-3 text-sm text-muted">Running each agent step. This can take up to a minute.</p>}

          {run && (
            <div className="mt-4 grid gap-4 lg:grid-cols-2">
              <div className="space-y-3">
                <div className="flex flex-wrap gap-2 text-sm">
                  <Badge tone={run.status === "succeeded" ? "green" : "red"}>{run.status}</Badge>
                  <span className="text-muted">
                    {(run.latency_ms / 1000).toFixed(1)} s · {run.prompt_tokens + run.completion_tokens} tokens
                  </span>
                </div>
                <p
                  className={`rounded-lg p-3 text-sm whitespace-pre-wrap ${
                    run.status === "succeeded" ? "bg-canvas" : "bg-red-50 text-danger"
                  }`}
                >
                  {run.status === "succeeded" ? run.output : run.error}
                </p>
              </div>
              <ol className="space-y-2">
                {tasks.map((s) => {
                  const out = s.output as { task_id?: string; agent_name?: string; answer?: string | null; error?: string | null };
                  return (
                    <li key={s.step_index} className="rounded-lg border border-line p-3 text-sm">
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-medium">
                          {nodeLabel(out.task_id ?? "")} <span className="text-muted">· {out.agent_name}</span>
                        </span>
                        <Badge tone={s.status === "succeeded" ? "green" : "red"}>{s.status}</Badge>
                      </div>
                      <p className="text-xs text-muted">{(s.latency_ms / 1000).toFixed(1)} s</p>
                      <p className={`mt-1 text-xs whitespace-pre-wrap ${s.status === "succeeded" ? "" : "text-danger"}`}>
                        {s.status === "succeeded" ? out.answer : out.error}
                      </p>
                    </li>
                  );
                })}
              </ol>
            </div>
          )}
        </Card>
      </div>
    </AgentsContext.Provider>
  );
}
