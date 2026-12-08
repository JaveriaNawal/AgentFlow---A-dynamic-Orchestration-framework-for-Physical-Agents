import { Cpu, Wrench } from "lucide-react";
import { Badge } from "../ui";
import type { RunStep } from "../../lib/api";

/** List of the model calls and tool calls of one run. Used by the Playground and Logs. */
export default function RunSteps({ steps }: { steps: RunStep[] }) {
  if (steps.length === 0) return <p className="text-sm text-muted">This run has no saved steps.</p>;
  return (
    <ol className="space-y-3">
      {steps.map((s) => (
        <StepItem key={s.step_index} step={s} />
      ))}
    </ol>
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
          {step.step_index}. {isTool ? `Tool: ${String(step.input.tool)}` : `Model: ${String(step.input.model)}`}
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
