"""Lab 8: leave request workflow with a manager approval step, built with Microsoft Agent Framework.

    employee message
      -> PII masking         names, emails, phones, IDs replaced by labels (Azure Language + code)   Lab 13
      -> intake agent        reads dates, days and type (model)            -> needs info? ask and stop
      -> whoami              who is signed in (HR MCP server, code)
      -> check_leave_request notice, balance, overlap, approver (code)     -> fails? explainer agent says why
      -> HUMAN GATE          workflow pauses; the approver signs in and answers yes/no
      -> four-eyes check     approver must be the employee's approver, not the employee (code)
      -> letter agent        writes the confirmation (model)

Agents only read and write text. Every decision comes from code: the HR MCP server's checks run as the
signed-in person, and the approval gate is a fixed step in the workflow that no model can skip.

Run (PowerShell, in the repo folder):
    az login                                   # account with access to the Foundry project
    uv sync --group workflow
    uv run python -m hr.workflow.leave_flow
"""
from __future__ import annotations

import asyncio
import os
import sys
from pathlib import Path
from typing import Optional

from agent_framework import Agent, RunContext, step, workflow
from agent_framework.foundry import FoundryChatClient
from azure.identity import AzureCliCredential, InteractiveBrowserCredential

from .hr_client import HrTools, unwrap
from .pii import PiiMasker
from .tracing import event, note, setup_tracing, span, trace_id
from .logic import (INTAKE_INSTRUCTIONS, approval_card, approver_problem, failed_checks, is_yes, parse_intake,
                    passes_policy)

APPROVAL_REQUEST_ID = "manager_approval"

EXPLAIN_INSTRUCTIONS = (
    "You tell an employee why their leave request can't go ahead yet. You get the request details and the result of "
    "each policy check. In two or three plain sentences, say which checks failed and what they could change. Quote the "
    "policy references exactly as given, e.g. (HR-POL-01 2.6). Use only numbers that appear in the details. Do not "
    "approve, reject or promise anything."
)
LETTER_INSTRUCTIONS = (
    "You write a short, friendly confirmation to an employee whose leave was approved. Use only the details given: "
    "dates, number of days, leave type and who approved it. Three or four sentences: what was approved, that it is "
    "approved by their manager, and a reminder to arrange handover with their team. No other policy advice."
)


def load_env(path: str = ".env") -> None:
    """Read KEY=VALUE lines from .env into the environment (existing variables win)."""
    p = Path(path)
    if not p.exists():
        return
    for line in p.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip('"'))


def env(name: str, default: Optional[str] = None) -> str:
    value = os.environ.get(name, default)
    if not value:
        sys.exit(f"Set {name} in .env (see .env.example).")
    return value


class SignIn:
    """Browser sign-in to the HR MCP server's app registration, one person per instance."""

    def __init__(self, who: str, login_hint: Optional[str] = None):
        self.who = who
        self.cred = InteractiveBrowserCredential(tenant_id=env("ENTRA_TENANT_ID"), client_id=env("ENTRA_API_CLIENT_ID"),
                                                 login_hint=login_hint)
        self.scope = f"api://{env('ENTRA_API_CLIENT_ID')}/HR.Read"

    def hr_tools(self) -> HrTools:
        print(f"\n[Sign in as the {self.who} in the browser window that opens.]")
        token = self.cred.get_token(self.scope).token
        return HrTools(env("HR_MCP_URL"), token=token, subscription_key=os.environ.get("HR_MCP_SUBSCRIPTION_KEY"))


def build_leave_workflow(employee: HrTools, approver_sign_in: SignIn, masker: Optional[PiiMasker] = None):
    chat = FoundryChatClient(project_endpoint=env("FOUNDRY_PROJECT_ENDPOINT"),
                             model=env("FOUNDRY_MODEL", "gpt-4.1-mini"), credential=AzureCliCredential())
    as_of = os.environ.get("HR_AS_OF", "2026-12-15")
    intake = Agent(client=chat, name="leave_intake", instructions=INTAKE_INSTRUCTIONS.replace("{today}", as_of))
    explainer = Agent(client=chat, name="leave_explainer", instructions=EXPLAIN_INSTRUCTIONS)
    letter = Agent(client=chat, name="leave_letter", instructions=LETTER_INSTRUCTIONS)

    # @step results are kept, so when the workflow resumes after the approval pause these don't run again.
    # The steps use objects captured from this function (agents, sign-ins), so each one gets an explicit name
    # and replay key: that is how Agent Framework recognises the same step when it resumes.
    # Lab 13: the model only ever sees the masked message. Who is asking comes from whoami, not from the text.
    @step(name="mask_message", replay_key=lambda message: "mask_message")
    async def mask_message(message: str) -> str:
        if masker is None:
            return message
        masked = await masker.mask(message)
        event("pii_masked", **{"hr.pii_source": masked.source, "hr.pii_found": sorted(masked.found),
                               "hr.pii_count": sum(masked.found.values())})
        return masked.text

    @step(name="read_request", replay_key=lambda message: "read_request")
    async def read_request(message: str) -> str:
        return (await intake.run(message)).text

    @step(name="who_is_asking", replay_key=lambda: "who_is_asking")
    async def who_is_asking() -> dict:
        return unwrap(await employee.call("whoami"))

    @step(name="check_policy",
          replay_key=lambda start_date, working_days, leave_type: f"check_policy:{start_date}:{working_days}:{leave_type}")
    async def check_policy(start_date: str, working_days: int, leave_type: str) -> dict:
        return unwrap(await employee.call("check_leave_request", {
            "start_date": start_date, "working_days": working_days, "leave_type": leave_type}))

    @step(name="explain_refusal", replay_key=lambda card: "explain_refusal")
    async def explain_refusal(card: str) -> str:
        return (await explainer.run(card)).text

    @step(name="who_is_approving", replay_key=lambda: "who_is_approving")
    async def who_is_approving() -> dict:
        return unwrap(await approver_sign_in.hr_tools().call("whoami"))

    @step(name="write_confirmation", replay_key=lambda details: "write_confirmation")
    async def write_confirmation(details: str) -> str:
        return (await letter.run(details)).text

    @workflow(name="leave_approval", description="Check a leave request, get the approver's decision, confirm it")
    async def leave_approval(message: str, ctx: RunContext) -> str:
        request = parse_intake(await read_request(await mask_message(message)))
        if not request.complete:
            note(**{"hr.outcome": "needs_info", "hr.missing": list(request.missing)})
            return "To check this request I need: " + ", ".join(request.missing) + "."

        me = await who_is_asking()
        check = await check_policy(request.start_date, request.working_days, request.leave_type)
        card = approval_card(me, check)
        failed_list = failed_checks(check)
        # What the code decided, on the trace: IDs, day counts and policy references only, no names or text.
        event("policy_check", **{"hr.employee_id": me["employee_id"], "hr.leave_type": request.leave_type,
                                 "hr.working_days": request.working_days, "hr.passed": passes_policy(check),
                                 "hr.failed_policies": [c["policy"] for c in failed_list]})
        if not passes_policy(check):
            note(**{"hr.outcome": "blocked_by_policy", "hr.failed_policies": [c["policy"] for c in failed_list]})
            failed = "; ".join(f"{c['rule']} ({c['policy']})" for c in failed_list)
            return card + "\n\n" + await explain_refusal(card + f"\nFailed checks: {failed}")

        # The gate: the workflow stops here until a person answers. No model can skip or answer it.
        answer = await ctx.request_info({"card": card, "approver_id": check["approver_id"]},
                                        response_type=str, request_id=APPROVAL_REQUEST_ID)

        approver = await who_is_approving()
        problem = approver_problem(approver, me, check)
        event("four_eyes_check", **{"hr.approver_expected": check["approver_id"],
                                    "hr.approver_signed_in": approver["employee_id"], "hr.passed": not problem})
        if problem:
            note(**{"hr.outcome": "wrong_approver"})
            return f"Not decided: {problem} The request is still waiting for its approver."
        if not is_yes(answer):
            note(**{"hr.outcome": "declined", "hr.approver_id": approver["employee_id"]})
            return (f"{approver['full_name']} did not approve this request "
                    f"({check['working_days']} day(s) from {check['start_date']}). Please talk to them before asking again.")
        note(**{"hr.outcome": "approved", "hr.approver_id": approver["employee_id"]})
        return await write_confirmation(card + f"\nApproved by: {approver['full_name']} ({approver['employee_id']})")

    return leave_approval


async def main() -> None:
    load_env()
    tracing = setup_tracing(env("FOUNDRY_PROJECT_ENDPOINT"))
    print("Northgate HR leave workflow. Describe the leave you want, or 'quit'."
          + (" Traces go to Foundry -> Traces." if tracing else ""))
    employee = SignIn("employee (e.g. Danish)", os.environ.get("EMPLOYEE_LOGIN_HINT")).hr_tools()
    me = unwrap(await employee.call("whoami"))
    print(f"Signed in as {me['full_name']} ({me['employee_id']}, {me['role_in_system']}). "
          "If that's the wrong person, quit, sign out of that account in your browser and start again.")
    approver = SignIn("approver (e.g. Test Approver)", os.environ.get("APPROVER_LOGIN_HINT"))
    masker = PiiMasker.from_env()
    print("PII masking: " + (f"on ({masker.endpoint})" if masker.enabled else "off"))
    while True:
        message = input("\nYou: ").strip()
        if message.lower() in {"quit", "exit", ""}:
            return
        wf = build_leave_workflow(employee, approver, masker).build()      # one built workflow per request
        # One trace per request, covering both runs: before the approval pause and after the answer.
        with span("leave_request", **{"hr.employee_id": me["employee_id"]}):
            result = await wf.run(message)
            pending = result.get_request_info_events()
            if pending:
                data = getattr(pending[0], "data", None) or {}
                event("paused_for_approval",
                      **{"hr.approver_id": data.get("approver_id") if isinstance(data, dict) else None})
                print("\n" + (data.get("card") if isinstance(data, dict) else str(data)))
                answer = input(f"\nApprover ({data.get('approver_id', '?') if isinstance(data, dict) else '?'}): "
                               "approve? yes/no: ")
                event("approver_answered")
                result = await wf.run(responses={APPROVAL_REQUEST_ID: answer})
            outputs = result.get_outputs()
            print("\nHR:", outputs[-1] if outputs else result.text or f"(finished: {result.get_final_state()})")
            if tracing and trace_id():
                print(f"(trace {trace_id()})")


if __name__ == "__main__":
    asyncio.run(main())
