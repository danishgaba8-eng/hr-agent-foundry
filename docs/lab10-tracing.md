# Lab 10: tracing

A trace shows what happened inside one answer: each search and tool call, the model calls, how long each took
and how many tokens they used. Foundry keeps them in the project's Application Insights.

## Agent traces in the portal

**Build → Traces** lists every run of every agent, with its duration, input and output tokens, an estimated
cost and, for evaluation runs, the evaluator scores. Open one to see its spans:

```
invoke_agent hr-assistant-eval:4                                   4.54 s
  execute_tool mcp_kb-knowledgebase772-qwcar.knowledge_base_retrieve 3.87 s   query + the chunks returned
  chat gpt-4.1-mini                                                0.59 s   3,273 tokens
```

The Lab 9 evaluation rows, read as traces, explained three things the scores couldn't:

| Question | What the trace shows | Why it matters |
|---|---|---|
| T14 "only 7 days' notice for a week?" | **One** search, for "notice period for a week of leave". No second search for the superseded version | Rule 5 asks for a separate search for the old policy. The model skipped it, so it never saw v2.0 and couldn't say where the 7 days came from |
| T05, T14 citations `【4:0†HR-POL-01 Leave Policy, clause 2.4】` | The knowledge base labels each chunk it returns `【4:0†source】` | The odd format is copied from the tool's output, not invented. The instructions need to say to replace it with `(HR-POL-xx, clause n.n)` |
| T17 "NHS rules on annual leave?" (after the Lab 9 fix) | 2 spans, **no search**, 0.8 s | Right answer, but rule 1 ("search for every question") was skipped: the new rule made the model refuse from the question alone |

Cost per answer, from the same list: about **1,870 input tokens with no search** (that's almost all
instructions) and **3,200 to 3,500 with one search** (the retrieved chunks), roughly ₹0.07 and ₹0.13 an answer
with gpt-4.1-mini. Search is about 85% of the time: 3.9 s of a 4.5 s answer.

## Workflow traces from code

The Lab 8 leave workflow runs on your machine, so its traces are sent from code
([hr/workflow/tracing.py](../hr/workflow/tracing.py)):

- **Agent Framework's own spans** for each agent and model call (`enable_instrumentation`).
- **One span per HR MCP call** (`hr_tool check_leave_request`, ...) with the tool name, the arguments (dates and
  day counts) and what the server decided: `ok`, `denied` with its policy reason, `rate_limited`, ...
- **One `leave_request` span per request** that holds both runs, before and after the approval pause, with
  events for `policy_check`, `paused_for_approval`, `approver_answered` and `four_eyes_check`, and the outcome:
  `needs_info`, `blocked_by_policy`, `wrong_approver`, `declined` or `approved`.

What goes on a trace: employee IDs, day counts, policy references, pass/fail and outcomes. What never goes on one:
what people typed, the agents' answers, names (`enable_sensitive_data=False`). An HR trace should let you debug
a decision without becoming a second copy of HR records.

The Application Insights connection string comes from the Foundry project through your `az login`, so there is
no key in `.env`. `TRACING=off` turns it off.

```
uv sync --group workflow
uv run python -m hr.workflow.leave_flow
```

Each result prints its trace ID; find it in **Build → Traces** (or Application Insights → Transaction search).

## Cost

Application Insights bills by data ingested, and the first 5 GB a month are free. A few hundred agent runs are
a few megabytes.
