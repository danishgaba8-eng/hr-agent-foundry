# Northgate HR Agent (Azure AI Foundry)

A multi-agent HR assistant for a fictional government health authority, built on **Azure AI Foundry**
over HR data in **Databricks** and an HR policy library.

> Work in progress. The data and policy library are in place; agents and tools are being built in phases.
> See [docs/roadmap.md](docs/roadmap.md).

Same core rule as [procurement-genai](https://github.com/danishgaba8-eng/procurement-genai):
**code computes, the model explains.** Headcounts, leave balances, budget variances, notice periods and
gratuity come from SQL or Python; the agents interpret verified results, cite policy clauses, and never
calculate figures themselves.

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
