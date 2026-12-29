# Lab 15: The HR agent asks the procurement agent (A2A)

"Are IT contractors over budget, and which suppliers do we spend the most with?" needs two departments. The HR agent
answers the budget part from its own tools and asks a procurement agent for the supplier part over the
Agent2Agent protocol (A2A).

```
hr-assistant-a2a ──► HR MCP server: budget_variance         (as the signed-in person)
        │
        └──A2A, own agent identity──► procurement-desk ──own agent identity──► procurement MCP server
                                                                                rank_suppliers, spend_totals,
                                                                                contract_terms (read-only)
```

## Why a new procurement agent

The original `procurement-analyst` uses function tools that run on a developer's machine. Called over A2A it has
nobody to run them, so it could only describe itself. `procurement-desk` ([agent.py](../procurement/agent.py)) has its
tools on a hosted MCP server instead ([mcp_server.py](../procurement/mcp_server.py)). They read a snapshot of the
synthetic data from the procurement project, computed with the same
definitions as its KPI views.

## Who may call what

No keys or shared secrets: every hop uses an Entra identity.

| Hop | Checked by |
|---|---|
| HR agent → procurement agent | Azure role **Foundry Agent Consumer**, given to the HR agent's own identity on that one agent |
| Procurement agent → its MCP server | Token issued by our tenant, for this API, to an ID in `ALLOWED_CALLERS`. An empty list lets nobody in |
| Person → HR tools | Unchanged from Lab 5: their own token and HR record |

There is no person on the procurement side, so its tools hold no HR data and can't change anything.

## Setup

1. Expose an API on a new app registration (no secret needed).
2. Container App `procurement-tools`, same image as the HR server, started with `-m procurement.mcp_server`, with
   `AUTH_MODE=entra`, `ENTRA_TENANT_ID`, `API_CLIENT_ID` and `ALLOWED_CALLERS`.
3. A project connection to it that signs in with the agent's identity, then
   `uv run python -m procurement.agent https://<container app>/mcp`, which creates the agent and turns A2A on. Put the
   printed identity in `ALLOWED_CALLERS`.
4. An A2A connection to `procurement-desk`, added as a tool to `hr-assistant-a2a`, and the role for the HR agent.
5. The extra instructions in [prompts/hr-assistant-a2a.md](../prompts/hr-assistant-a2a.md).

## Verified (29 Dec 2026)

| Part | Answer | Source |
|---|---|---|
| IT contractors | Q1 AED 38,200 under; Q2 and Q3 AED 225,400 (34.0%) over in each quarter | HR tools |
| Professional services suppliers | Pearl 9,924,203.47; Meridian 8,552,746.48; Blue Dhow 7,685,404.99 | Procurement agent |

Run twice, 19 seconds each, and only the supplier question went over A2A. The first call after a quiet spell took
about 100 seconds, while the servers woke up.

## Found on the way

- **The agents mixed up their sources.** At first the HR agent sent the budget question to procurement and guessed
  a department code. The instructions now say, part by part, which source answers what.
- **"IT contractor" isn't a supplier category.** Contractors are bought under Professional Services, together with other
  consultants. The procurement agent says so instead of implying a match.
- **Two true facts are not a cause.** A department over budget and a list of large suppliers don't show that a supplier
  caused the overrun. The instructions rule out saying it.
- **A label written by a model isn't proof.** The HR agent sometimes left out "From the procurement agent". The web app
  now takes that from the call itself ([Lab 11](lab11-web-app.md)).

## Known limits

- The supplier figures are a snapshot, not a live query.
- The two data sets are not linked: there is no key between an HR budget line and a supplier.
