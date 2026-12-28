"""Lab 14: check travel expense claims against HR-POL-04.

    uv run python -m hr.expenses                    # every claim in data/receipts/claims.json
    uv run python -m hr.expenses TRV-002 --explain  # one claim, plus a note to the employee from the model
    uv run python -m hr.expenses --refresh          # read the receipts again instead of using saved results

Document Intelligence reads the receipts, code decides every amount, and with --explain a model writes the note
from the decided lines only. Sign in first with az login (Foundry User on the Foundry resource is enough).
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

from .reader import ReceiptReader, endpoint
from .rules import Report, check_claim

DATA = Path("data/receipts")

EXPLAIN_INSTRUCTIONS = (
    "You write a short note to an employee about their travel expense claim. You get the lines HR's checks "
    "produced. In four to seven plain sentences: what is paid in total, each item that was reduced (claimed and "
    "paid amounts) or not paid and why, and whether the claim was late. Mention a manual check only if 'For HR to "
    "check by hand' names a receipt; if it says none, don't mention manual checks at all. "
    "Quote each policy reference exactly as given, e.g. (HR-POL-04 3.2). "
    "Use only amounts that appear in the lines; never work out a new figure. Don't approve or promise anything "
    "beyond the lines."
)


def render(claim: dict, report: Report) -> str:
    out = [f"{claim['claim_id']}  {claim['destination']}  {claim['depart']} to {claim['return']}  "
           f"submitted {claim['submitted']}"]
    for l in report.lines:
        out.append(f"  {l.status:<9} {l.claimed_aed:>10,.2f} -> {l.paid_aed:>10,.2f}  {l.item}")
        out.append(f"            {l.reason} ({l.policy})")
    for n in report.notes:
        out.append(f"  note: {n}")
    if report.blocked:
        out.append(f"  NOT PAID: {report.blocked}")
    out.append(f"  Total paid: AED {report.total_paid:,.2f}"
               + (f"   ({len(report.to_check)} receipt(s) for HR to check)" if report.to_check else ""))
    return "\n".join(out)


def explain_input(text: str, report: Report) -> str:
    """What the model gets: the report, plus the manual checks spelled out so it has no gap to fill."""
    names = ", ".join(l.item for l in report.to_check) or "none"
    return f"{text}\n  For HR to check by hand: {names}"


async def explain(text: str) -> str:
    import os

    from agent_framework import Agent
    from agent_framework.foundry import FoundryChatClient
    from azure.identity import AzureCliCredential

    chat = FoundryChatClient(project_endpoint=os.environ["FOUNDRY_PROJECT_ENDPOINT"],
                             model=os.environ.get("FOUNDRY_MODEL", "gpt-4.1-mini"), credential=AzureCliCredential())
    agent = Agent(client=chat, name="expense_explainer", instructions=EXPLAIN_INSTRUCTIONS)
    return (await agent.run(text)).text


def main() -> None:
    from ..workflow.leave_flow import load_env

    load_env()
    p = argparse.ArgumentParser(description="Check travel expense claims against HR-POL-04")
    p.add_argument("claim_ids", nargs="*", help="claim IDs (default: all)")
    p.add_argument("--refresh", action="store_true", help="read the receipts again")
    p.add_argument("--explain", action="store_true", help="add a note to the employee written by the model")
    args = p.parse_args()

    url = endpoint()
    if not url:
        sys.exit("Set FOUNDRY_PROJECT_ENDPOINT (or DOCINTEL_ENDPOINT) in .env.")
    from azure.identity import AzureCliCredential
    reader = ReceiptReader(url, AzureCliCredential(), DATA / "extracted", refresh=args.refresh)

    claims = json.loads((DATA / "claims.json").read_text())
    for claim in claims:
        if args.claim_ids and claim["claim_id"] not in args.claim_ids:
            continue
        receipts = [reader.read(DATA / name) for name in claim["receipts"]]
        for r in receipts:
            print(f"read {r.file}: {r.kind}, {r.merchant}, date {r.date}, stay {r.arrival} to {r.departure}, "
                  f"{r.currency} {r.total} (confidence {r.confidence})")
        report = check_claim(claim, receipts)
        text = render(claim, report)
        print("\n" + text + "\n")
        if args.explain:
            print("Note to the employee:\n" + asyncio.run(explain(explain_input(text, report))) + "\n")


if __name__ == "__main__":
    main()
