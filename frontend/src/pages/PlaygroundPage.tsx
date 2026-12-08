import { useEffect, useRef, useState, type KeyboardEvent, type ReactNode } from "react";
import { Bot, Cpu, RotateCcw, Send, User, Wrench } from "lucide-react";
import { Badge, Button, Card, Field, Select, TextArea } from "../components/ui";
import { apiGet, apiPost, type Agent, type ChatMessage, type Run, type RunStep } from "../lib/api";

/** The backend accepts at most 20 earlier messages as history. */
const MAX_HISTORY = 20;

type Message = ChatMessage & { failed?: boolean };

export default function PlaygroundPage() {
  const [agents, setAgents] = useState<Agent[]>([]);
  const [agentId, setAgentId] = useState("");
  const [messages, setMessages] = useState<Message[]>([]);
  const [text, setText] = useState("");
  const [sending, setSending] = useState(false);
  const [lastRun, setLastRun] = useState<Run | null>(null);
  const [error, setError] = useState("");
  const endRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    apiGet<Agent[]>("/agents?status=active")
      .then((list) => {
        setAgents(list);
        if (list.length) setAgentId(list[0].id);
      })
      .catch((e) => setError((e as Error).message));
  }, []);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, sending]);

  const agent = agents.find((a) => a.id === agentId);

  function newChat() {
    setMessages([]);
    setLastRun(null);
    setError("");
  }

  async function send() {
    const message = text.trim();
    if (!message || !agentId || sending) return;
    const history: ChatMessage[] = messages
      .filter((m) => !m.failed)
      .slice(-MAX_HISTORY)
      .map(({ role, content }) => ({ role, content }));

    setMessages((list) => [...list, { role: "user", content: message }]);
    setText("");
    setSending(true);
    setError("");
    try {
      const run = await apiPost<Run>(`/agents/${agentId}/chat`, { message, history });
      setLastRun(run);
      setMessages((list) => [
        ...list,
        run.status === "succeeded" && run.output
          ? { role: "assistant", content: run.output }
          : { role: "assistant", content: run.error ?? "The agent could not answer.", failed: true },
      ]);
    } catch (e) {
      setMessages((list) => [...list, { role: "assistant", content: (e as Error).message, failed: true }]);
    } finally {
      setSending(false);
    }
  }

  function onKey(e: KeyboardEvent<HTMLTextAreaElement>) {
    // Enter sends, Shift + Enter makes a new line.
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      send();
    }
  }

  return (
    <div className="flex flex-col gap-6 lg:flex-row lg:items-start">
      {/* ---------- Chat ---------- */}
      <Card className="flex min-w-0 flex-1 flex-col">
        <div className="mb-4 flex flex-wrap items-end gap-3">
          <div className="min-w-56 flex-1">
            <Field label="Agent">
              <Select
                value={agentId}
                onChange={(e) => {
                  setAgentId(e.target.value);
                  newChat();
                }}
              >
                {agents.length === 0 && <option value="">No active agents</option>}
                {agents.map((a) => (
                  <option key={a.id} value={a.id}>
                    {a.name}
                  </option>
                ))}
              </Select>
            </Field>
          </div>
          <Button variant="secondary" onClick={newChat}>
            <RotateCcw size={16} /> New chat
          </Button>
        </div>

        {agent && (
          <div className="mb-4 flex flex-wrap items-center gap-2 text-xs text-muted">
            <span>Model: {agent.model.display_name}</span>
            {agent.fallback_model && <span>· Fallback: {agent.fallback_model.display_name}</span>}
            <span>· Tools: {agent.tool_count}</span>
          </div>
        )}

        {error && <p className="mb-4 rounded-lg bg-red-50 px-4 py-3 text-sm text-danger">{error}</p>}

        <div className="h-[28rem] space-y-4 overflow-y-auto rounded-lg bg-canvas p-4">
          {messages.length === 0 && !sending && (
            <p className="pt-24 text-center text-sm text-muted">
              Ask the agent something. Try a question that needs a tool, such as "What is 12 times 5?"
            </p>
          )}
          {messages.map((m, i) => (
            <Bubble key={i} message={m} />
          ))}
          {sending && (
            <div className="flex items-center gap-2 text-sm text-muted">
              <Bot size={16} /> Thinking... the first answer can take up to 30 s while the model loads.
            </div>
          )}
          <div ref={endRef} />
        </div>

        <div className="mt-4 flex items-end gap-2">
          <TextArea
            value={text}
            onChange={(e) => setText(e.target.value)}
            onKeyDown={onKey}
            placeholder="Type a message. Enter sends, Shift + Enter adds a new line."
            className="min-h-12"
            rows={2}
          />
          <Button onClick={send} disabled={sending || !text.trim() || !agentId}>
            <Send size={16} /> Send
          </Button>
        </div>
      </Card>

      {/* ---------- Steps of the last run ---------- */}
      <Card title="Last run" className="w-full shrink-0 lg:w-96">
        {!lastRun ? (
          <p className="text-sm text-muted">Each model call and tool call of the last answer shows here.</p>
        ) : (
          <div className="space-y-4">
            <div className="grid grid-cols-3 gap-2 text-center">
              <Metric label="Status" value={<Badge tone={lastRun.status === "succeeded" ? "green" : "red"}>{lastRun.status}</Badge>} />
              <Metric label="Time" value={`${(lastRun.latency_ms / 1000).toFixed(1)} s`} />
              <Metric label="Tokens" value={lastRun.prompt_tokens + lastRun.completion_tokens} />
            </div>
            <ol className="space-y-3">
              {lastRun.steps.map((s) => (
                <StepItem key={s.step_index} step={s} />
              ))}
            </ol>
          </div>
        )}
      </Card>
    </div>
  );
}

function Bubble({ message }: { message: Message }) {
  const mine = message.role === "user";
  return (
    <div className={`flex gap-2 ${mine ? "flex-row-reverse" : ""}`}>
      <div
        className={`grid h-8 w-8 shrink-0 place-items-center rounded-full ${mine ? "bg-sidebar text-white" : "bg-brand text-white"}`}
      >
        {mine ? <User size={15} /> : <Bot size={15} />}
      </div>
      <div
        className={`max-w-[80%] rounded-xl px-4 py-2 text-sm whitespace-pre-wrap ${
          mine ? "bg-sidebar text-white" : message.failed ? "border border-red-200 bg-red-50 text-danger" : "border border-line bg-surface"
        }`}
      >
        {message.content}
      </div>
    </div>
  );
}

function Metric({ label, value }: { label: string; value: ReactNode }) {
  return (
    <div className="rounded-lg bg-canvas p-2">
      <p className="text-xs text-muted">{label}</p>
      <div className="mt-1 text-sm font-medium">{value}</div>
    </div>
  );
}

function StepItem({ step }: { step: RunStep }) {
  const isTool = step.step_type === "tool_call";
  const ok = step.status === "succeeded";
  const toolCalls = (step.output.tool_calls ?? []) as { name: string }[];
  const tokens = (step.prompt_tokens ?? 0) + (step.completion_tokens ?? 0);

  return (
    <li className="rounded-lg border border-line p-3 text-sm">
      <div className="mb-1 flex items-center justify-between gap-2">
        <span className="flex items-center gap-2 font-medium">
          {isTool ? <Wrench size={15} className="text-muted" /> : <Cpu size={15} className="text-muted" />}
          {step.step_index + 1}. {isTool ? `Tool: ${String(step.input.tool)}` : `Model: ${String(step.input.model)}`}
        </span>
        <Badge tone={ok ? "green" : "red"}>{step.status}</Badge>
      </div>
      <p className="text-xs text-muted">
        {step.latency_ms} ms{!isTool && tokens > 0 ? ` · ${tokens} tokens` : ""}
      </p>

      {isTool && (
        <pre className="mt-2 overflow-auto rounded bg-canvas p-2 font-mono text-xs whitespace-pre-wrap">
          {`in:  ${JSON.stringify(step.input.arguments)}\nout: ${ok ? JSON.stringify(step.output.output) : step.error}`}
        </pre>
      )}
      {!isTool && toolCalls.length > 0 && (
        <p className="mt-1 text-xs">Asked for: {toolCalls.map((c) => c.name).join(", ")}</p>
      )}
      {!isTool && !ok && step.error && <p className="mt-1 text-xs text-danger">{step.error}</p>}
    </li>
  );
}
