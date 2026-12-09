

DAILY LOGS 

# AgentFlow Daily Logs

## 30 Nov 2026

**Javeria**
- Created the GitHub repository and the AgentFlow FYP project board
- Set up the starter code on my Fedora laptop and pushed it to GitHub
- Ran PostgreSQL and Redis with Docker, the FastAPI backend and the React frontend
- Problem: Docker gave "permission denied". Fixed by adding my user to the docker group
- Problem: git push was rejected because GitHub already had a README. Fixed by setting `pull.rebase false`, pulling and pushing again

## 1 Dec 2026

**Javeria**
- Set up the lab PC: Python 3.12.10, Node.js 26.14.0, Docker 29.10.1, Ollama 0.40.19 and Ubuntu on WSL2
- Checked the NVIDIA driver (610.88, CUDA 13.3) and the RTX 5070 Ti with 16 GB on Windows and inside Ubuntu
- Tested Ollama llama3.1:8b (51.4 s cold start, 0.8 s warm) and Gemini 3.5 Flash-Lite (1.5 s) through AgentFlow
- Problem: Docker could not download images on the lab network (EOF error). Fixed by retrying the pull
- Problem: the PC clock had the wrong time zone. Fixed by setting it to UTC+05:00

## 2 Dec 2026

**Javeria**
- Installed vLLM 0.34.0 in Ubuntu and served Qwen2.5-3B-Instruct on port 8001
- Tested vLLM (809 ms) and Gemini (2754 ms) through AgentFlow
- Created the 8 database tables with SQLAlchemy and an Alembic migration, 10 tests pass
- Added the model registry API: save providers and models, test any saved model
- Provider API keys are encrypted in the database and shown masked
- Tested a saved Ollama model through the registry (6917 ms on first load)
- Added the agent registry API and the tool registry API
- Added 3 built in tools (calculator, current time, word count) and 2 sample agents, 27 tests pass

**Ghazia**
- Set up the project on my Fedora laptop and ran the frontend
- Matched the sidebar, top bar, colours and fonts to the Figma Dashboard
- Renamed "Agent Playground" to "Playground" and added the user card to the sidebar
- Problem: git push rejected my GitHub password. Fixed by logging in with the GitHub CLI
- Added reusable UI components: Button, Card, Badge, form fields, Table and Panel
- Built the Models & Resources screen with provider keys and the fallback chain
- Built the Agents screen with the create agent form, tool selection and status change
- Connected the Models and Agents screens to the real API, so agents created in the UI are saved

## 8 Dec 2026

**Javeria**
- Added the tool executor: built in tools run in a separate process with a time limit
- Inputs are checked against each tool's schema before the tool runs
- Tested by hand: calculator returned 60 in 104 ms, a missing input was caught before running
- A slow tool is stopped at its timeout (tested with wait_seconds), 33 tests pass
- Agent runner added. General Assistant on Llama 3.1 used the calculator (answer 60) and get_current_time (Karachi time in 1.6 s). 
- Every step is saved with tokens and latency, and the Gemini fallback takes over if the main model fails. 
- Fixed tool use with a clearer system prompt and added tzdata for Windows. 41 tests pass
- Added login with JWT: email and password give a 12 hour token, passwords stored as scrypt hashes
- Created the first admin user, and chat runs are now saved under the logged in user, 51 tests pass
- Login stays optional (AUTH_REQUIRED=false) until the frontend Login page sends the token
- Added the MCP server registry: connect servers by command (stdio) or URL (Streamable HTTP)
- The demo MCP server was online with 3 tools over both stdio and Streamable HTTP
- Discovered its tools and saved them in the tool registry (demo__add_numbers, demo__menu_lookup, demo__reverse_text), 58 tests pass
- MCP tools now run through the tool executor, and agents can use them in chat
- Created a Waiter agent with the demo__menu_lookup MCP tool: "The chicken karahi costs 1800 PKR and is spicy." (8.2 s)
- Added managed MCP servers: AgentFlow serves its own built in tools over MCP and starts or stops them from the API, 64 tests pass
- Added the orchestrator as a LangGraph graph: planner, assigner, parallel executor and aggregator (POST /orchestrate)
- The assigner chooses agents by capability, tools, cost and latency, and independent tasks run in parallel
- Problem: the first orchestrated request gave a wrong total (1950 instead of 2550 PKR), because the planner gave the calculation to the Waiter, which has no calculator. Fixed by showing the planner each agent's tools
- After the fix: prices, total (2550 PKR) and a code review in one request, using 3 agents in 19.6 s, 81 tests pass
- Added saved workflows: React Flow graph with input, agent and output nodes, checked before running (POST /workflows/{id}/run)
- A saved workflow skips the planner: same request gave 2550 PKR in 9.5 s with 204 + 74 tokens, against 19.6 s and 692 + 315 tokens through the planner
- Wrote docs/workflow-format.md for the Workflow canvas, 92 tests pass
- Problem: the Waiter guessed a price when its prompt was not strict. Fixed by telling it to always call the menu tool and never guess
- Problem: workflow runs showed 0 tokens, because they did not add up their agents' tokens. Fixed, so parent runs now count the planner, every agent task and the combining step
- Problem: the restaurant team answered 2350 and then 7650 instead of 2550 PKR. The Waiter wrote its own subtotals, and the next agent treated them as prices and multiplied again. Fixed by telling the aggregator which results are final and by passing exact tool results to the tasks that depend on them
- Restaurant team now answers 2550 PKR
- Added agent groups (/agent-groups) with sequential, parallel and hierarchical coordination. In a hierarchical group the lead agent plans among its members
- Problem: the restaurant team answered 2350 and then 7650 instead of 2550 PKR. The Waiter wrote its own totals, and the other agents trusted them. Fixed by telling the aggregator which results are final and by passing exact tool results to the tasks that depend on them
- Restaurant team now answers 2550 PKR in 13.6 s with 2259 + 270 tokens. 106 tests pass
- Added live progress with Server Sent Events for orchestrator, workflow and group runs. Each step reaches the screen while the run is still going
- Added live progress with Server Sent Events. The restaurant team streamed every step and answered 2550 PKR in 9.9 s
- Added a planner test with 10 sample requests. First run: 10/10 valid plans, 10/10 right agents and 8/10 right answers
- Problem: in the 30 run test most plans failed because Gemini's free tier limit was reached. Fixed by adding a pause between runs


**Ghazia**
- Built the Tools screen with the add tool form and test runs through the tool executor
- Built the Playground: General Assistant used the calculator for 2334566 × 7328829 and answered correctly in 1.7 s (593 tokens)
- Connected the Login page to JWT login, so the sidebar shows the signed in user
- Connected the Dashboard to real counts: 3 agents, 7 tools, 4 MCP servers and a 100% success rate over 17 runs
- Built the MCP Servers screen: connect a server, discover its tools, test a tool call and create a new server from built in tools
- Built the Workflow canvas with React Flow: node palette, Node Inspector, check, save, load and test runs with green or red nodes
- Ran Waiter then General Assistant as a saved workflow: 3 biryanis and 2 kheers = 2550 PKR
- Problem: the Waiter guessed a biryani price (750 instead of 650). Fixed by telling it in the node instruction to use the menu tool and not to calculate
- Added edit forms for agents and tools, and fixed the Waiter's prompt so it always uses the menu tool

## 9 Dec 2026

**Javeria**
- Finished the planner test with 10 sample requests run 3 times each: 29 of 30 passed, average 4.4 s and 1679 tokens
- Problem: the karahi request was right only 1 of 5 times (3604, 7200 and "2 people"). Fixed by new planner rules that always use a separate calculation task. It was then right 5 of 5 times
- Problem: 30 runs in a row hit the Gemini free tier limit. Fixed by a pause between runs
- Wrote the Checkpoint A demo steps (docs/demo-checkpoint-a.md)
- Added retries with backoff and a local Ollama fallback for the planner, so a Gemini 429 error no longer breaks a run. The demo request still gives 2550 PKR in 8.7 s