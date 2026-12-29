"""Lab 14: read receipts with Azure Document Intelligence (prebuilt-receipt) on the Foundry resource.

The receipt model needs no LLM: it returns typed fields (merchant, dates, total and currency) with a confidence
for each. Hotel folios come back as docType "receipt.hotel" with ArrivalDate and DepartureDate.

Each result is saved to data/receipts/extracted/<file>.json, so a second run doesn't call the service again.
--refresh reads the receipts again. The tests don't use these files: they check the mapping on a small example in the
same shape.

Dates on UAE and UK receipts are day/month/year, so the request asks for the en-GB locale: without it,
10/11/2026 can come back as 11 October instead of 10 November.
"""
from __future__ import annotations

import base64
import json
import os
import re
import time
import urllib.request
from pathlib import Path
from typing import Any, Optional

from .rules import Receipt

API_VERSION = "2024-11-30"
SCOPE = "https://cognitiveservices.azure.com/.default"
CURRENCIES = ("AED", "GBP", "USD", "EUR", "SAR", "OMR", "QAR", "KWD", "BHD", "INR")


def _value(field: Optional[dict]) -> Any:
    if not field:
        return None
    for key in ("valueString", "valueDate", "valueNumber", "valueCurrency"):
        if key in field:
            return field[key]
    return field.get("content")


def receipt_from_result(file: str, result: dict) -> Receipt:
    """Turn a prebuilt-receipt analyzeResult into a Receipt. Missing fields stay None for the rules to flag."""
    docs = result.get("documents") or []
    if not docs:
        return Receipt(file)
    doc = docs[0]
    f = doc.get("fields", {})
    total = _value(f.get("Total")) or {}
    amount = total.get("amount") if isinstance(total, dict) else total
    currency = total.get("currencyCode") if isinstance(total, dict) else None
    if not currency:                       # fall back to a currency code printed on the receipt, if there's one
        found = {c for c in CURRENCIES if re.search(rf"\b{c}\b", result.get("content", ""))}
        currency = found.pop() if len(found) == 1 else None
    arrival, departure = _value(f.get("ArrivalDate")), _value(f.get("DepartureDate"))
    kind = "hotel" if "hotel" in (doc.get("docType") or "") or (arrival and departure) else "other"
    return Receipt(file=file, kind=kind, merchant=_value(f.get("MerchantName")),
                   date=_value(f.get("TransactionDate")), arrival=arrival, departure=departure,
                   total=float(amount) if amount is not None else None, currency=currency,
                   confidence=doc.get("confidence"))


def endpoint() -> Optional[str]:
    explicit = os.environ.get("DOCINTEL_ENDPOINT", "").strip()
    if explicit:
        return explicit.rstrip("/")
    from ..workflow.pii import language_endpoint      # same Foundry resource
    return language_endpoint()


class ReceiptReader:
    def __init__(self, endpoint: str, credential: Any, cache_dir: Path, locale: str = "en-GB",
                 refresh: bool = False, poll_seconds: float = 1.0):
        self.endpoint, self.credential, self.cache_dir = endpoint, credential, cache_dir
        self.locale, self.refresh, self.poll_seconds = locale, refresh, poll_seconds

    def _request(self, method: str, url: str, body: Optional[dict] = None) -> tuple[dict, dict]:
        token = self.credential.get_token(SCOPE).token
        req = urllib.request.Request(url, method=method, data=json.dumps(body).encode() if body else None,
                                     headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=30) as resp:
            raw = resp.read()
            return (json.loads(raw) if raw else {}), dict(resp.headers)

    def analyze(self, path: Path) -> dict:
        url = (f"{self.endpoint}/documentintelligence/documentModels/prebuilt-receipt:analyze"
               f"?api-version={API_VERSION}&locale={self.locale}")
        _, headers = self._request("POST", url, {"base64Source": base64.b64encode(path.read_bytes()).decode()})
        operation = headers.get("Operation-Location") or headers.get("operation-location")
        for _ in range(60):
            time.sleep(self.poll_seconds)
            status, _ = self._request("GET", operation)
            if status.get("status") == "succeeded":
                return status["analyzeResult"]
            if status.get("status") == "failed":
                raise RuntimeError(f"Document Intelligence failed on {path.name}: {status.get('error')}")
        raise TimeoutError(f"Document Intelligence did not finish {path.name}")

    def read(self, path: Path) -> Receipt:
        cached = self.cache_dir / f"{path.name}.json"
        if cached.exists() and not self.refresh:
            result = json.loads(cached.read_text())
        else:
            result = self.analyze(path)
            self.cache_dir.mkdir(parents=True, exist_ok=True)
            cached.write_text(json.dumps(result, indent=1))
        return receipt_from_result(path.name, result)
