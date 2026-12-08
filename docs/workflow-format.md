# Workflow Format (Workflow canvas ↔ backend)

**Status:** proposed by Javeria on 8 Dec 2026. Ghazia, please check it and say what to change before building the canvas.

## Summary

A saved workflow is the **React Flow graph** from the Workflow canvas, saved as it is: a list of `nodes` and a list of `edges`. The canvas can send what React Flow gives (`nodes`, `edges`), and the backend keeps extra React Flow fields such as `width`, `selected` or `style`.

There are three node types:

| Node type | How many | `data` fields | Meaning |
| --- | --- | --- | --- |
| `input` | exactly 1 | `label` | The user's request enters here |
| `agent` | 1 to 12 | `agent_id` (required), `instruction`, `label` | One agent does one step |
| `output` | exactly 1 | `label` | The final answer comes out here |

**Edges** show the order. An edge from agent A to agent B means B waits for A and receives A's result. Agent nodes connected to the output node give the final answer. If more than one is connected, the backend combines their answers into one.

## Example

Find the menu prices, then calculate the total, and review code at the same time:

```json
{
  "nodes": [
    { "id": "in", "type": "input", "position": { "x": 0, "y": 120 }, "data": { "label": "Request" } },
    { "id": "prices", "type": "agent", "position": { "x": 250, "y": 40 },
      "data": { "label": "Find prices", "agent_id": "<Waiter id>", "instruction": "Find the prices of the dishes in the request" } },
    { "id": "total", "type": "agent", "position": { "x": 500, "y": 40 },
      "data": { "label": "Total", "agent_id": "<General Assistant id>", "instruction": "Calculate the total with the calculator" } },
    { "id": "review", "type": "agent", "position": { "x": 250, "y": 200 },
      "data": { "label": "Review code", "agent_id": "<Code Reviewer id>", "instruction": "Review the code in the request for bugs" } },
    { "id": "out", "type": "output", "position": { "x": 750, "y": 120 }, "data": { "label": "Answer" } }
  ],
  "edges": [
    { "id": "e1", "source": "in", "target": "prices" },
    { "id": "e2", "source": "prices", "target": "total" },
    { "id": "e3", "source": "total", "target": "out" },
    { "id": "e4", "source": "in", "target": "review" },
    { "id": "e5", "source": "review", "target": "out" }
  ]
}
```

Here `prices` and `review` run at the same time. `total` runs after `prices`. The answer combines `total` and `review`.

## Rules the backend checks

1. Exactly one `input` node and one `output` node.
2. At least one `agent` node and at most 12.
3. Every agent node has an `agent_id` of an **active** agent.
4. Every agent node is reached from the input node, and something connects into it.
5. At least one agent node connects to the output node.
6. No cycles. Nothing connects into the input node, nothing leaves the output node, and the input never connects straight to the output.

A workflow that breaks a rule can still be **saved as a draft**. It just cannot run until it is fixed.

## TypeScript types for the canvas

```ts
type WorkflowNodeType = "input" | "agent" | "output";

interface WorkflowNodeData {
  label?: string;
  agent_id?: string;     // required for agent nodes
  instruction?: string;  // what this agent should do; empty means "Answer the request"
}

interface WorkflowGraph {
  nodes: { id: string; type: WorkflowNodeType; position: { x: number; y: number }; data: WorkflowNodeData }[];
  edges: { id?: string; source: string; target: string }[];
}
```

## API

| Route | Use |
| --- | --- |
| `POST /workflows/validate` with a `WorkflowGraph` | Check the canvas before saving. Answer: `valid`, `problem` (show it to the user), `layers` (nodes that run together) |
| `GET /workflows` | List, each with `valid` and `problem` |
| `POST /workflows` with `{ name, description, graph }` | Save a new workflow |
| `GET /workflows/{id}` | Load one onto the canvas |
| `PATCH /workflows/{id}` with any of `{ name, description, graph }` | Save changes |
| `DELETE /workflows/{id}` | Remove |
| `POST /workflows/{id}/run` with `{ request }` | Run it. The answer is a run (`mode: "workflow"`) with steps `plan`, `assign`, one `task` per agent node (the `task_id` is the node id) and `aggregate` |

The `task` steps use the **node id** as `task_id`, so the canvas can colour each node by its step's `status` (`succeeded` or `failed`) after a run.

## Questions for Ghazia

- Are `input`, `agent` and `output` enough node types for the Figma design, or does it show others (for example tool or condition nodes)?
- Should the instruction box be on the node itself or in the Node Inspector panel?
