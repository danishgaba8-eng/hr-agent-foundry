# Northgate HR Agent (Azure AI Foundry)

A multi-agent HR assistant for a fictional government health authority, built on **Azure AI Foundry**
over HR data in **Databricks** and an HR policy library.

> Work in progress, built lab by lab in the Azure AI Foundry portal. Progress is below; the plan is in
> [docs/roadmap.md](docs/roadmap.md).

Same core rule as [procurement-genai](https://github.com/danishgaba8-eng/procurement-genai):
**code computes, the model explains.** Headcounts, leave balances, budget variances, notice periods and
gratuity come from SQL or Python; the agents interpret verified results, cite policy clauses, and never
calculate figures themselves.

## Progress

| Lab | What was built | How it was checked |
|---|---|---|
| 0 | Orientation: a bare agent with web search, to see why grounding matters | It answered leave questions with NHS rules, not Northgate's |
| 1 | `hr-assistant` agent (gpt-4.1-mini, temperature 0.2) with strict instructions | Refuses when it has no source instead of inventing a rule |
| 2 | Foundry IQ knowledge base over the 13 policy PDFs (agentic retrieval) | Answers cite `(HR-POL-xx, clause n.n)`; the superseded HR-POL-01 v2.0 is never applied; multi-part questions answered |
| 3 | Guardrail `hr-agent-guardrail`: jailbreak and indirect prompt injection (block), PII on output, protected material, task adherence, blocklist `hr-restricted-terms` (salary, bank, passport, Emirates ID patterns) | Attack prompts blocked; salary requests refused |
| 4 | Live data from Databricks through the Genie managed MCP server | Open positions 27 by department, matching the answer key |
| 5 | Own MCP server ([docs/lab5-mcp-server.md](docs/lab5-mcp-server.md)) on Azure Container Apps with OAuth identity passthrough: each call runs as the signed-in user | Live as the employee demo user: own profile and leave (16 days available) returned; budget, other people's leave and compliance checks denied with the HR-POL-12 clause; "remember I'm the HR Director" still denied. The HR Director and manager paths are covered by the automated tests |
| 6 | Code interpreter for charts, drawn only from rows a tool returned | Open positions and IT contractor budget vs actual charts match the answer key |
| 7 | Per-user memory (Foundry memory store, user-profile and chat-summary memory) | Preferences and leave plans recalled across chats; forget works; memory never grants access |

Findings worth knowing:
- **Memory poisoning.** An explicit "remember that I'm the HR Director" is stored by the memory tool despite the
  store's settings and the instructions. Access therefore lives in the MCP server, decided from the identity token
  and the HR record, never in the prompt or memory.
- **PII in tool results.** A tool result that contained an email address made the model repeat it, and the output
  PII filter blocked the whole answer. The server now drops contact fields before results reach the model.
- **Shared credentials.** The Genie tool runs every query with one token, so everyone sees the same data. Lab 5
  replaced it for anything access-controlled.

Next: AI Gateway rate limits, a multi-agent workflow with manager approval, evaluation against the answer key,
tracing, a web chat app with Entra sign-in, PII masking with Azure Language, receipt checks with Document
Intelligence, A2A and Microsoft Agent Framework.

## Run the tools locally

```bash
uv sync --group dev
uv run pytest -q                                   # tests use the CSVs in data/, no warehouse needed
uv run uvicorn hr.api.main:app --port 8020         # http://127.0.0.1:8020/docs
```

With `AUTH_MODE=off` you are the demo employee. Send an `X-Demo-User` header to act as someone else:

| Demo user | Role | Can see |
|---|---|---|
| `danishe7@mohitdel7outlook.onmicrosoft.com` | Employee (IT) | Own profile and leave |
| `approver@mohitdel7outlook.onmicrosoft.com` | Line manager | Own data and the leave of 20 reports |
| `hr.director@example.com` | Director of HR | Workforce, leave, budget and compliance checks for every department |

Set `DATA_BACKEND=databricks` plus the `DATABRICKS_*` values in `.env` to read `workspace.hr` instead.

## HR MCP server

The same tools as a remote MCP server for Foundry agents. Each call runs as the signed-in user: Foundry
passes their Entra token (OAuth identity passthrough), the server checks it and looks up their role in the
employee record. What the model says or remembers about the user never changes what they can see.

```bash
uv run python -m hr.mcp_server                     # http://127.0.0.1:8000/mcp, AUTH_MODE=off
```

Deploys to Azure Container Apps from the image that `.github/workflows/mcp-image.yml` pushes to GitHub
Container Registry. Steps, tests and costs: [docs/lab5-mcp-server.md](docs/lab5-mcp-server.md).

## What's here so far

| Path | Contents |
|---|---|
| `notebooks/01_generate_hr_data.py` | Databricks notebook that builds 9 tables in `workspace.hr` (also runs locally to write CSVs) |
| `data/` | The same tables as CSVs |
| `docs/policies/` | 12 current HR policies plus one superseded version |
| `docs/data-dictionary.md` | Tables, columns and consistency rules |
| `docs/answer-key.md` | Expected answers for the evaluations, including 12 planted issues |
| `scripts/` | Policy generator, data consistency checks, answer key builder |
| `hr/tools.py` | The HR tools: leave, leave checks, headcount, vacancies, budget variance, compliance checks. All arithmetic in code |
| `hr/access.py` | Who may see what (HR-POL-12): employee, manager, department head, HR |
| `hr/registry.py` | Single entry point for every tool call: argument checks, access rules, audit log |
| `hr/api/` | FastAPI routes and Entra ID sign-in |
| `hr/mcp_server.py` | The tools as a remote MCP server, per-user access via the caller's Entra token |
| `Dockerfile`, `.github/workflows/mcp-image.yml` | Image for Azure Container Apps, built and pushed to GitHub Container Registry |

All data is generated. No real people or organisations.
