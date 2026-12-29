"""Turns an agent response into what the page shows. Plain code, no model.

Three things the instructions alone could not make reliable (Labs 9, 10 and 15):
- 【4:0†source】 markers are removed, or turned into (HR-POL-xx, clause n.n) when the marker holds the citation;
- the policies an answer cites are listed under it, taken from the citations in the text;
- a procurement answer is labelled from the A2A call recorded in the response, not from what the model wrote.
"""
from __future__ import annotations

import json
import re
from typing import Any, Optional
from urllib.parse import urlparse

POLICIES = {
    "01": "Leave Policy", "02": "Allowances and Benefits", "03": "Code of Conduct", "04": "Business Travel",
    "05": "Recruitment and Workforce Planning", "06": "Performance Management", "07": "Probation and Confirmation",
    "08": "Training and Development", "09": "Grievance and Disciplinary Procedure",
    "10": "Resignation and End of Service", "11": "Working Hours and Overtime", "12": "HR Data Protection and Access",
}
_MARKER = re.compile(r"[ \t]*【([^】]*)】")
_POLICY = re.compile(r"HR-POL-(\d{2})")
_CLAUSE = re.compile(r"(?:clause\s*)?(\d+\.\d+(?:\s*[-–]\s*\d+\.\d+)?)|(Annex\s+[A-Z])\b", re.I)


def _marker(match: re.Match) -> str:
    inside = match.group(1).split("†", 1)[-1]
    policy = _POLICY.search(inside)
    if not policy:
        return ""
    clause = _CLAUSE.search(inside, policy.end())
    if not clause:
        return f" (HR-POL-{policy.group(1)})"
    where = f"clause {clause.group(1)}" if clause.group(1) else clause.group(2)
    return f" (HR-POL-{policy.group(1)}, {where})"


def clean_text(text: str) -> str:
    text = _MARKER.sub(_marker, text)
    # The same citation twice in a row: the model wrote it and the marker held it too.
    text = re.sub(r"(\(HR-POL-[^)]*\))(?:\s*\1)+", r"\1", text)
    text = re.sub(r"[ \t]+([.,;:])", r"\1", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def policies_cited(text: str) -> list[str]:
    seen = dict.fromkeys(_POLICY.findall(text))
    return [f"HR-POL-{n} {POLICIES[n]}" for n in seen if n in POLICIES]


def _plain(value: Any) -> str:
    """The text inside a tool output, which may be a string, JSON in a string, or nested A2A parts."""
    if isinstance(value, str):
        stripped = value.strip()
        if stripped[:1] in "{[":
            try:
                return _plain(json.loads(stripped)) or stripped
            except json.JSONDecodeError:
                pass
        return stripped
    if isinstance(value, list):
        return "\n".join(dict.fromkeys(t for t in map(_plain, value) if t))
    if isinstance(value, dict):
        if isinstance(value.get("text"), str):
            return _plain(value["text"])
        # A2A keeps the question in "history"; only the answer is wanted.
        for key in ("artifacts", "parts", "content", "output", "result", "message", "status", "root"):
            if isinstance(value.get(key), (dict, list)):
                found = _plain(value[key])
                if found:
                    return found
    return ""


def _question(arguments: Any) -> str:
    if isinstance(arguments, str):
        try:
            arguments = json.loads(arguments)
        except json.JSONDecodeError:
            return arguments.strip()
    if isinstance(arguments, dict):
        for value in arguments.values():
            if isinstance(value, str):
                return value.strip()
        return _plain(arguments)
    return ""


def _procurement(items: list[dict]) -> Optional[dict]:
    """What was sent to the procurement agent and what came back, from the A2A items in the response."""
    calls = [i for i in items if "a2a" in str(i.get("type", ""))]
    if not calls:
        return None
    asked, answers, failed = [], [], False
    for item in calls:
        if not str(item["type"]).endswith("_output"):
            asked.append(_question(item.get("arguments")))
        answers.append(_plain(item.get("output")))
        failed = failed or item.get("status") == "failed" or bool(item.get("error"))
    asked, answers = [a for a in asked if a], [clean_text(a) for a in answers if a]
    return {"asked": "\n".join(asked), "answer": "\n\n".join(answers), "failed": failed and not answers}


def _https(link: Any) -> Optional[str]:
    if isinstance(link, str):
        parts = urlparse(link)
        if parts.scheme == "https" and parts.hostname:
            return link
    return None


def read_response(response: dict) -> dict:
    """{"kind": "answer" | "consent" | "error", ...} for the page."""
    items = [i for i in response.get("output") or [] if isinstance(i, dict)]
    for item in items:
        if item.get("type") == "oauth_consent_request":
            link = _https(item.get("consent_link"))
            if link:
                return {"kind": "consent", "link": link}
            return {"kind": "error", "message": "The HR tools need you to sign in, but no valid link came back."}

    texts, files = [], []
    for item in items:
        if item.get("type") != "message":
            continue
        for part in item.get("content") or []:
            if part.get("type") == "refusal":
                texts.append(part.get("refusal") or "")
            elif part.get("type") == "output_text":
                texts.append(part.get("text") or "")
                for note in part.get("annotations") or []:
                    if note.get("type") == "container_file_citation" and note.get("container_id") and note.get("file_id"):
                        files.append({"container_id": note["container_id"], "file_id": note["file_id"],
                                      "name": note.get("filename") or "file"})

    text = clean_text("\n\n".join(t for t in texts if t))
    procurement = _procurement(items)
    if not text:
        if response.get("status") in {"failed", "incomplete"}:
            return {"kind": "error", "message": "The agent stopped before it finished. Please ask again."}
        return {"kind": "error", "message": "The agent sent no answer. Please ask again."}
    claimed = "from the procurement agent" in text.lower()
    # Links the model writes to files inside its sandbox don't work outside it.
    text = re.sub(r"!?\[([^\]]*)\]\(sandbox:[^)]*\)", r"\1", text)
    unique = list({(f["container_id"], f["file_id"]): f for f in files}.values())
    return {"kind": "answer", "text": text, "policies": policies_cited(text), "procurement": procurement,
            "unconfirmed_procurement": claimed and not procurement, "files": unique,
            "cut_short": response.get("status") == "incomplete"}
