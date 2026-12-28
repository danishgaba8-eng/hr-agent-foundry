"""Lab 13: mask personal data in what an employee types, before any model or log sees it.

    "Hi, I'm Danish Gaba (EMP-0001), call me on +971 50 123 4567"
 -> "Hi, I'm [PERSON] ([EMPLOYEE_ID]), call me on [PHONE]"

Azure Language PII detection (on the Foundry resource, signed in with az login) finds names, emails, phone
numbers, addresses and card or bank numbers. Dates are deliberately left alone: the intake agent needs them
to read the leave request. Employee IDs (EMP-0001, EXEC-001) are not something Azure knows, so a pattern in
code masks those. If the service can't be reached, the same patterns mask emails and phone numbers and the
trace says the fallback was used; names then stay, because only the service can find them.

Who the person is never comes from the message anyway: the workflow asks the HR MCP server (whoami).

Try it: uv run python -m hr.workflow.pii "Hi, I'm Danish Gaba (EMP-0001), call me on +971 50 123 4567"
PII_MASKING=off turns it off. LANGUAGE_ENDPOINT defaults to the Foundry resource behind FOUNDRY_PROJECT_ENDPOINT.
"""
from __future__ import annotations

import asyncio
import json
import os
import re
import urllib.request
from collections import Counter
from dataclasses import dataclass, field
from typing import Any, Callable, Optional
from urllib.parse import urlsplit

API_VERSION = "2024-11-01"
SCOPE = "https://cognitiveservices.azure.com/.default"

# Azure categories to mask, and the label each becomes. Anything not listed (Date, Organization, Quantity...)
# stays as written. The labels keep the sentence readable for the model: "[PERSON]" rather than "*****".
LABELS = {
    "Person": "[PERSON]",
    "Email": "[EMAIL]",
    "PhoneNumber": "[PHONE]",
    "Address": "[ADDRESS]",
    "IPAddress": "[IP_ADDRESS]",
    "CreditCardNumber": "[CARD_NUMBER]",
    "InternationalBankingAccountNumber": "[IBAN]",
}

# Code-side patterns: always for IDs, and for emails and phones when the service is unavailable.
EMPLOYEE_ID = re.compile(r"\b(?:EMP|EXEC)-\d{3,}\b", re.IGNORECASE)
EMAIL = re.compile(r"\b[\w.+-]+@[\w-]+(?:\.[\w-]+)+\b")
PHONE = re.compile(r"(?<![\w-])\+?\d[\d ()-]{7,}\d\b")


@dataclass
class Masked:
    text: str
    found: dict[str, int] = field(default_factory=dict)   # label -> how many, e.g. {"[PERSON]": 1}
    source: str = "language"                               # "language", "fallback" or "off"


def apply_entities(text: str, entities: list[dict[str, Any]]) -> tuple[str, Counter]:
    """Replace each entity span (code-point offsets) whose category we mask. Overlaps keep the first span."""
    found: Counter = Counter()
    spans = []
    for e in entities:
        label = LABELS.get(e.get("category", ""))
        if label:
            spans.append((int(e["offset"]), int(e["offset"]) + int(e["length"]), label))
    out, pos = [], 0
    for start, end, label in sorted(spans):
        if start < pos:
            continue
        out.append(text[pos:start])
        out.append(label)
        found[label] += 1
        pos = end
    out.append(text[pos:])
    return "".join(out), found


def apply_patterns(text: str, *, emails_and_phones: bool) -> tuple[str, Counter]:
    found: Counter = Counter()
    patterns = [(EMPLOYEE_ID, "[EMPLOYEE_ID]")]
    if emails_and_phones:
        patterns += [(EMAIL, "[EMAIL]"), (PHONE, "[PHONE]")]
    for pattern, label in patterns:
        def swap(m, label=label):
            # A phone needs 9+ digits, so dates such as 2027-01-05 (8 digits) are left alone.
            if label == "[PHONE]" and sum(c.isdigit() for c in m.group()) < 9:
                return m.group()
            found[label] += 1
            return label
        text = pattern.sub(swap, text)
    return text, found


def language_endpoint() -> Optional[str]:
    """LANGUAGE_ENDPOINT, or the resource root of the Foundry project endpoint."""
    explicit = os.environ.get("LANGUAGE_ENDPOINT", "").strip()
    if explicit:
        return explicit.rstrip("/")
    project = os.environ.get("FOUNDRY_PROJECT_ENDPOINT", "").strip()
    if not project or "<" in project:
        return None
    parts = urlsplit(project)
    return f"{parts.scheme}://{parts.netloc}"


class PiiMasker:
    def __init__(self, endpoint: Optional[str], credential: Any = None,
                 post: Optional[Callable[[str, dict, dict], dict]] = None, timeout: float = 10.0):
        self.endpoint = endpoint
        self.credential = credential
        self.timeout = timeout
        self._post = post or self._http_post        # tests pass a fake

    @classmethod
    def from_env(cls) -> "PiiMasker":
        if os.environ.get("PII_MASKING", "on").strip().lower() in {"off", "0", "false", "no"}:
            return cls(None)
        from azure.identity import AzureCliCredential
        return cls(language_endpoint(), AzureCliCredential())

    @property
    def enabled(self) -> bool:
        return self.endpoint is not None

    def _http_post(self, url: str, headers: dict, body: dict) -> dict:
        req = urllib.request.Request(url, data=json.dumps(body).encode(), headers=headers, method="POST")
        with urllib.request.urlopen(req, timeout=self.timeout) as resp:
            return json.loads(resp.read())

    def _detect(self, text: str) -> list[dict]:
        token = self.credential.get_token(SCOPE).token
        body = {
            "kind": "PiiEntityRecognition",
            "parameters": {"modelVersion": "latest", "piiCategories": list(LABELS),
                           "stringIndexType": "UnicodeCodePoint"},
            "analysisInput": {"documents": [{"id": "1", "language": "en", "text": text}]},
        }
        result = self._post(f"{self.endpoint}/language/:analyze-text?api-version={API_VERSION}",
                            {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}, body)
        docs = result.get("results", {}).get("documents", [])
        if not docs:
            errors = result.get("results", {}).get("errors") or result.get("error") or "no result"
            raise RuntimeError(f"PII detection failed: {errors}")
        return docs[0].get("entities", [])

    def mask_sync(self, text: str) -> Masked:
        if not self.enabled or not text.strip():
            return Masked(text, {}, "off")
        try:
            masked, found = apply_entities(text, self._detect(text))
            source, fallback = "language", False
        except Exception as e:                       # service down, no role, network: mask what code can
            print(f"[PII service unavailable ({type(e).__name__}); masking emails, phones and IDs in code only.]")
            masked, found, source, fallback = text, Counter(), "fallback", True
        masked, more = apply_patterns(masked, emails_and_phones=fallback)
        found.update(more)
        return Masked(masked, dict(found), source)

    async def mask(self, text: str) -> Masked:
        return await asyncio.to_thread(self.mask_sync, text)


if __name__ == "__main__":                  # uv run python -m hr.workflow.pii "text to mask"
    import sys

    from .leave_flow import load_env

    load_env()
    result = PiiMasker.from_env().mask_sync(" ".join(sys.argv[1:]) or input("Text: "))
    print(f"{result.source}: {result.text}\nfound: {result.found}")
