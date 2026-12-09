# Checkpoint A demo (Tue 15 Dec 2026)

Demo for Dr. Muzammil Ahmed and Shah Haseeb Ahmad Khan. About 15 minutes on the lab PC.

## Before the demo (30 minutes early)

1. PowerShell window 1:
   ```powershell
   cd C:\FYP\agentflow
   git pull
   docker compose up -d
   ollama run llama3.1:8b "hi"
   ```
   The last command loads the model into the GPU so the first demo answer is fast.
2. PowerShell window 2 (backend):
   ```powershell
   cd C:\FYP\agentflow\backend
   .\.venv\Scripts\Activate.ps1
   uvicorn app.main:app --port 8000
   ```
3. PowerShell window 3 (frontend):
   ```powershell
   cd C:\FYP\agentflow\frontend
   npm run dev
   ```
4. Open the frontend in the browser and log in. Open http://localhost:8000/docs in a second tab.
5. Run each demo request once as a warm up. Do not run the planner test today, so Gemini keeps its free quota for the demo.

## Demo steps

| # | Show | Where | Expected result | Who |
|---|---|---|---|---|
| 1 | The idea: a planner splits a request, picks agents, runs tasks in parallel and combines results | One slide or the architecture doc | | Javeria |
| 2 | Models: Gemini, Ollama and vLLM in one registry | Models & Resources screen | All models listed and enabled | Ghazia |
| 3 | Agents and their tools | Agents and Tools screens | General Assistant, Code Reviewer, Waiter | Ghazia |
| 4 | One agent with a tool: "What is 15 * 4?" | Playground, General Assistant | 60, with a calculator step | Ghazia |
| 5 | MCP tool: "What is the price of chicken karahi?" | Playground, Waiter | 1800 PKR, with a demo__menu_lookup step | Ghazia |
| 6 | Orchestrator: "What do 3 chicken biryanis and 2 kheers cost in total?" | /docs, POST /orchestrate (or the frontend if ready) | 2550 PKR, steps plan, assign, task, aggregate | Javeria |
| 7 | Live progress | PowerShell, curl.exe on /agent-groups/{id}/run/stream | Events arrive one by one, 2550 PKR | Javeria |
| 8 | Saved workflow on the canvas | Workflow screen, Test Flow | Nodes turn green, 2550 PKR | Ghazia |
| 9 | Agent group (Restaurant team) | Agent Groups screen | 2550 PKR with each task shown | Ghazia |
| 10 | Logs: every step is saved | Logs screen | The runs from this demo | Ghazia |
| 11 | Testing: planner test results | docs/planner-test-results.md | 29 of 30 passed | Javeria |
| 12 | Problems we found and fixed | Short list below | | Javeria |

Live stream command for step 7 (body.json made with Notepad beforehand):
```powershell
curl.exe -N -X POST -H "Content-Type: application/json" --data "@body.json" http://localhost:8000/agent-groups/23767fb3-0c1a-44c7-89d5-703c52235977/run/stream
```

## Problems to mention (step 12)

- The Waiter did maths in its head (1950). Fixed by showing the planner each agent's tools.
- The aggregator chose a wrong intermediate total (2350). Fixed by marking results as intermediate or final.
- An agent multiplied subtotals again (7650). Fixed by passing exact tool results to the next task.
- Gemini's free tier limit made plans fail in long tests. Fixed in the test with a pause. Planned: retries and a local fallback planner.

## If something goes wrong

| Problem | What to do |
|---|---|
| Gemini error 429 or quota | Wait one minute and run again. Say that retries and a local fallback are planned. |
| First answer is very slow | Ollama is loading the model. Wait, then run again. |
| Wrong total | Open the run steps and explain which agent made the mistake. This shows why every step is saved. |
| Backend not reachable | Check window 2. Restart uvicorn. |
| Login fails | Keep `AUTH_REQUIRED=false` for the demo. |

## Questions to ask the supervisors

1. Should the repository be Private until the final evaluation?
2. Which scenario should we build first after the demo: the coding team (GitHub MCP) or the restaurant (orders and payments)?
3. Is the planner test with 10 requests enough for Checkpoint A, or should we add more?
