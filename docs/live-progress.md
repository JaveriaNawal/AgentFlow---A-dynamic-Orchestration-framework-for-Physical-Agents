# Live progress (Server Sent Events)

These routes run the same way as the normal run routes. They send each step while the run is going, so the screen does not have to wait for the end.

| Route | Same body as |
|---|---|
| `POST /orchestrate/stream` | `POST /orchestrate` |
| `POST /workflows/{id}/run/stream` | `POST /workflows/{id}/run` |
| `POST /agent-groups/{id}/run/stream` | `POST /agent-groups/{id}/run` |

## Events

| Event | When | Data |
|---|---|---|
| `run_started` | the parent run is saved | `run_id`, `mode`, `input` |
| `plan` | the plan is ready | the plan step (`step_index`, `plan`, tokens) |
| `assign` | agents are chosen | `assignments` |
| `task_started` | an agent starts a task | `task_id`, `description`, `agent_name` |
| `task` | a task is finished | `task_id`, `agent_name`, `ok`, `answer`, `tool_facts`, tokens, `run_id` |
| `aggregate` | the final answer is combined | `answer`, tokens |
| `done` | the run is saved | the whole run, the same as `GET /runs/{run_id}` |
| `error` | the run could not start or crashed | `detail`, `status_code` |

Every stream ends with `done` or `error`. Lines that start with `:` are keep alive comments every 15 seconds and can be ignored. A wrong id still gives a normal 404 before the stream starts.

If the browser closes the stream, the run still finishes and is saved. Read it later with `GET /runs/{run_id}`.

## Reading it in the frontend

`EventSource` only sends GET requests, so use `fetch` and read the body:

```ts
const res = await fetch(`${API}/agent-groups/${id}/run/stream`, {
  method: "POST",
  headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}` },
  body: JSON.stringify({ request }),
});
const reader = res.body!.getReader();
const decoder = new TextDecoder();
let buffer = "";
while (true) {
  const { value, done } = await reader.read();
  if (done) break;
  buffer += decoder.decode(value, { stream: true });
  const parts = buffer.split("\n\n");
  buffer = parts.pop()!;
  for (const part of parts) {
    if (part.startsWith(":")) continue; // keep alive
    const kind = part.match(/^event: (.*)$/m)?.[1];
    const data = JSON.parse(part.match(/^data: (.*)$/m)?.[1] ?? "{}");
    onEvent(kind, data); // for example: mark a node as running on task_started
  }
}
```
