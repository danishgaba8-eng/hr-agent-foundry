# Roadmap

Each phase maps features from the course *Microsoft Foundry: AI Agents, Foundry IQ, MCP, A2A & RAG* onto the HR agent.

| Phase | Feature | In this project |
|---|---|---|
| 1. Foundations | Data and policies | 9 Databricks tables, 13 policy PDFs, answer key |
| | HR tool layer | FastAPI tools over Databricks; Entra ID sign-in; access by role (employee, manager, HR); salaries never returned |
| | Foundry IQ | Knowledge base over the policy index with agentic retrieval; must cite the current policy version |
| 2. Agents | Foundry SDK, multi-agent | Orchestrator + Policy, Workforce & Budget, and Leave agents |
| | Tools | Function tools, OpenAPI tool, code interpreter (charts from verified data only), multi-tool agents |
| | Memory store | Per-user preferences and context |
| 3. Protocols | MCP | HR tools as an MCP server on Azure Container Apps |
| | AI Gateway | API Management in front of models and MCP tools: rate and token limits |
| | A2A | HR agent calls the procurement agent (e.g. IT contractor suppliers behind the contractor overspend) |
| 4. Multi-modal | PII masking | Azure Language PII redaction on free text before the model and logs |
| | Document Intelligence | Travel expense receipts checked against per-diem and hotel limits (HR-POL-04), in code |
| 5. Workflows | Foundry workflows | Leave request with manager approval (human in the loop); resignation workflow with notice and gratuity computed in code |
| | Microsoft Agent Framework | Parallel leave checks (balance, notice, overlap, cover) in MAF, visualised in DevUI |
| 6. Quality | Evaluations | Code checks + Foundry judges against `docs/answer-key.md`; tracing to Application Insights |

Not included: Claude models (not available on a free-trial subscription), Bing web search and browser automation (separately billed, little value here).
