# Lab 8: leave workflow with a manager approval step

Foundry's portal workflows were retired on 1 December 2026, so this workflow is code, built with
**Microsoft Agent Framework** (functional workflow API: `@workflow`, `@step`, `ctx.request_info`).

```
employee message
  -> intake agent          reads start date, working days, type            (model)
  -> whoami                 who is signed in                               (HR MCP server)
  -> check_leave_request    notice, balance, overlap, approver             (HR MCP server)
       fails -> explainer agent says which checks failed and the clauses   (model)
  -> HUMAN GATE             the workflow pauses until the approver answers
  -> four-eyes check        approver signs in; must be the employee's approver, not the employee (code)
  -> letter agent           writes the confirmation                        (model)
```

Agents read and write text only. The policy checks, who must approve and whether the person approving may do
so are code, run as the signed-in people. The gate is a step in the workflow, so no model can skip it or answer it.

Files: `hr/workflow/leave_flow.py` (workflow and terminal app), `hr/workflow/logic.py` (decisions, tested in
`tests/test_leave_workflow_logic.py`), `hr/workflow/hr_client.py` (calls the HR MCP server as a person).

## One-time setup

1. **App registration** `hr-mcp-server` → Authentication → Add a platform → **Mobile and desktop applications** →
   custom redirect URI `http://localhost` → Configure. Then **Advanced settings → Allow public client flows: Yes**
   → Save. This lets the terminal app sign people in through the browser.
2. `.env` (copy from `.env.example`): `FOUNDRY_PROJECT_ENDPOINT` (Foundry → project → Overview → endpoint),
   `FOUNDRY_MODEL=gpt-4.1-mini`, `ENTRA_TENANT_ID`, `ENTRA_API_CLIENT_ID`, `HR_MCP_URL`
   (the Container App's `/mcp`, or the gateway's `/hr/mcp` plus `HR_MCP_SUBSCRIPTION_KEY`), and optionally
   `EMPLOYEE_LOGIN_HINT` / `APPROVER_LOGIN_HINT` so the right account is offered at each sign-in.
3. `az login` with an account that can use the Foundry project, then `uv sync --group workflow`.

## Run

```
uv run python -m hr.workflow.leave_flow
```

A browser opens: sign in as the employee. Type a request. If it passes the checks, the approval card is shown and
the workflow pauses; type yes or no, then sign in as the approver in the browser.

| Test | Expected |
|---|---|
| "I'd like 5 days annual leave from 8 March 2027" → yes, approver signs in | Confirmation letter naming the approver |
| Same → no | "did not approve" |
| Same → yes, but the employee signs in as the approver | "You can't approve your own leave (HR-POL-01 2.5)" |
| "20 days from 4 January 2027" | Explainer: balance (16 available) and overlap with LR-02244 failed, HR-POL-01 2.6 |
| "Can I take some leave?" | Asks for the start date and number of days |

## Limits

- Nothing is written back: the workflow checks and records the decision in its output, but there is no
  `submit_leave_request` tool yet, so HR data doesn't change.
- The approver answers in the same terminal. In production the gate would go to the approver's Teams or email
  and resume from a checkpoint when they reply.
- The functional workflow API is marked experimental in Agent Framework.
