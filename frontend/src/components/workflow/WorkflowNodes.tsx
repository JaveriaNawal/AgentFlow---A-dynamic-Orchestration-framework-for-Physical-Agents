import { createContext, useContext, type ReactNode } from "react";
import { Handle, Position, type Node, type NodeProps, type NodeTypes } from "@xyflow/react";
import { Bot, Flag, MessageSquareText } from "lucide-react";
import type { Agent, WorkflowNodeData } from "../../lib/api";

/** Node data on the canvas: the saved fields plus the status of the last run (never saved). */
export type CanvasData = WorkflowNodeData & { runStatus?: "succeeded" | "failed" };
export type CanvasNode = Node<CanvasData>;

/** The agents list, so an agent node can show its agent's name. */
export const AgentsContext = createContext<Agent[]>([]);

const STATUS_RING: Record<string, string> = {
  succeeded: "border-brand ring-2 ring-brand/30",
  failed: "border-danger ring-2 ring-red-200",
};

function Frame({
  selected,
  status,
  icon,
  kind,
  title,
  subtitle,
  children,
}: {
  selected?: boolean;
  status?: string;
  icon: ReactNode;
  kind: string;
  title: string;
  subtitle?: string;
  children?: ReactNode;
}) {
  const ring = status ? STATUS_RING[status] : selected ? "border-brand ring-2 ring-brand/20" : "border-line";
  return (
    <div className={`w-52 rounded-xl border bg-surface px-3 py-2 shadow-sm ${ring}`} data-status={status ?? ""}>
      <div className="flex items-center gap-2">
        <div className="grid h-7 w-7 shrink-0 place-items-center rounded-lg bg-brand-soft text-success">{icon}</div>
        <div className="min-w-0">
          <p className="font-mono text-[10px] tracking-wide text-muted uppercase">{kind}</p>
          <p className="truncate text-sm font-medium">{title}</p>
        </div>
      </div>
      {subtitle && <p className="mt-1 truncate text-xs text-muted">{subtitle}</p>}
      {status && (
        <p className={`mt-1 text-xs font-medium ${status === "succeeded" ? "text-success" : "text-danger"}`}>{status}</p>
      )}
      {children}
    </div>
  );
}

function InputNodeView({ data, selected }: NodeProps<CanvasNode>) {
  return (
    <>
      <Frame
        selected={selected}
        status={data.runStatus}
        icon={<MessageSquareText size={15} />}
        kind="Trigger"
        title={data.label || "User Query"}
        subtitle="The request enters here"
      />
      <Handle type="source" position={Position.Right} />
    </>
  );
}

function AgentNodeView({ data, selected }: NodeProps<CanvasNode>) {
  const agents = useContext(AgentsContext);
  const agent = agents.find((a) => a.id === data.agent_id);
  return (
    <>
      <Handle type="target" position={Position.Left} />
      <Frame
        selected={selected}
        status={data.runStatus}
        icon={<Bot size={15} />}
        kind="Invoke Agent"
        title={data.label || agent?.name || "New agent step"}
        subtitle={agent ? agent.name : "Choose an agent in the Node Inspector"}
      />
      <Handle type="source" position={Position.Right} />
    </>
  );
}

function OutputNodeView({ data, selected }: NodeProps<CanvasNode>) {
  return (
    <>
      <Handle type="target" position={Position.Left} />
      <Frame
        selected={selected}
        status={data.runStatus}
        icon={<Flag size={15} />}
        kind="Final Response"
        title={data.label || "Answer"}
        subtitle="The final answer comes out here"
      />
    </>
  );
}

export const NODE_TYPES: NodeTypes = {
  input: InputNodeView,
  agent: AgentNodeView,
  output: OutputNodeView,
};
