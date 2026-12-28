# Lab 13: PII masking

Employees type free text: "Hi, I'm Danish (EMP-0001), call me on +971 50 123 4567". The leave workflow's
intake agent only needs the dates, the number of days and the leave type, so everything that identifies a
person is replaced before the model sees it ([hr/workflow/pii.py](../hr/workflow/pii.py)).

```
Hi, I'm Danish Gaba (EMP-0001). Please call me on +971 50 123 4567 or mail danish.test@example.com.
I need 3 days of annual leave from 5 January 2027.
                                   ↓
Hi, I'm [PERSON] ([EMPLOYEE_ID]). Please call me on [PHONE] or mail [EMAIL].
I need 3 days of annual leave from 5 January 2027.
```

Who is asking never comes from the message: the workflow asks the HR MCP server (`whoami`), which reads the
signed-in token. So masking costs the workflow nothing.

## Trying it in the portal first

The Foundry resource already includes Azure Language, so no new resource or key was needed: **Build → Services
→ Text PII redaction**. Your account needs **Foundry User** on the resource (it already had it). With the
message above, the playground found:

| Text | Category | Confidence |
|---|---|---|
| Danish Gaba | Person | 98% |
| +971 50 123 4567 | PhoneNumber | 100% |
| danish.test@example.com | Email | 80% |
| 5 January 2027 | Date | 99% |
| EMP-0001 | *(not found)* | |

Two things to change for HR, both done in code:

- **Dates are kept.** By default the service masks them, and then the intake agent can't read the request. The
  code asks only for the categories it masks (Person, Email, PhoneNumber, Address, IPAddress, card and IBAN).
- **Employee IDs are masked by a pattern** (`EMP-0001`, `EXEC-001`), because the service doesn't know them.

Labels like `[PERSON]` replace the playground's `*****`, so the sentence still reads naturally for the model.

## In the workflow

```
employee message
  -> mask_message   Azure Language + ID pattern         event pii_masked: source, categories, count
  -> intake agent   sees only the masked text
  -> whoami, check_leave_request, approval gate, letter  (unchanged)
```

- `mask_message` is a workflow step, so it isn't run again when the workflow resumes after the approval pause.
- If the service can't be reached, emails, phones and IDs are still masked by patterns, names are not, and the
  trace records `hr.pii_source = fallback` so it can be found.
- `PII_MASKING=off` turns it off; `LANGUAGE_ENDPOINT` defaults to the Foundry resource.
- Test it on its own: `uv run python -m hr.workflow.pii "text"`.

## Verified run (28 Dec 2026)

The message above, through the full workflow: approved by Test Approver (EMP-0039), trace
`17fd349f81473269764b13caa21fb686`, 48 rows in Application Insights. Searching every row of that trace
(name, message, all attributes):

| Looked for | Rows |
|---|---|
| `pii_masked` event | 1 (source `language`; EMAIL, EMPLOYEE_ID, PERSON, PHONE) |
| The surname | 0 |
| The phone number | 0 |
| The email address | 0 |
| The message text | 0 |
| The confirmation letter | 0 |
| Outcome | `approved` |

```kusto
union dependencies, traces, requests, customEvents
| where operation_Id == "<trace id>"
| extend all = strcat(name, message, tostring(customDimensions))
| summarize rows = count(), masked_events = countif(all has "pii_masked"),
            has_name = countif(all has "<surname>"), has_phone = countif(all has "<last digits>"),
            has_email = countif(all has "<email>")
```

The trace was already free of text from Lab 10 (`enable_sensitive_data=False`). What Lab 13 adds is that the
model never receives the details either, and the trace proves it ran.

## Cost

PII detection is billed per 1,000 text records; one leave request is one record, so testing costs very little.
