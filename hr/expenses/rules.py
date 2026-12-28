"""Lab 14: HR-POL-04 checks on a travel expense claim, in code.

Document Intelligence reads each receipt (reader.py); this module decides what is paid. A model may explain the
result afterwards, but every amount here comes from the claim, the receipt fields and the policy numbers below.

HR-POL-04 v2.1:
  3.1  Daily allowance AED 600 within the GCC, AED 900 elsewhere, covering meals and local transport.
  3.2  Hotels at actual cost up to AED 1,200 a night, or AED 1,800 in cities listed in Annex B.
  4.1  Claims with receipts within 30 days of return; more than 60 days after return are not paid.

Annex B is referred to but not published in HR-POL-04, so no city gets the higher cap: hotels are capped at
AED 1,200 and the line says so. (HR-POL-02 has an "Annex B" too, but it is the salary bands, not a city list.)
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Optional

ALLOWANCE_GCC = 600
ALLOWANCE_OTHER = 900
HOTEL_CAP = 1200
CLAIM_DAYS = 30
CLAIM_DAYS_MAX = 60


@dataclass
class Receipt:
    file: str
    kind: str = "other"                    # "hotel" or "other" (meals, taxis, ...)
    merchant: Optional[str] = None
    date: Optional[str] = None             # transaction date, YYYY-MM-DD
    arrival: Optional[str] = None          # hotels only
    departure: Optional[str] = None
    total: Optional[float] = None
    currency: Optional[str] = None
    confidence: Optional[float] = None


@dataclass
class Line:
    item: str
    claimed_aed: float
    paid_aed: float
    status: str                            # paid, capped, not_paid, check, allowance
    policy: str
    reason: str


@dataclass
class Report:
    claim_id: str
    lines: list[Line] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    blocked: Optional[str] = None          # set when the whole claim can't be paid

    @property
    def total_paid(self) -> float:
        return 0.0 if self.blocked else round(sum(l.paid_aed for l in self.lines), 2)

    @property
    def to_check(self) -> list[Line]:
        return [l for l in self.lines if l.status == "check"]


def _d(s: Optional[str]) -> Optional[date]:
    return date.fromisoformat(s) if s else None


def trip_days(claim: dict) -> int:
    return (_d(claim["return"]) - _d(claim["depart"])).days + 1


def check_claim(claim: dict, receipts: list[Receipt]) -> Report:
    report = Report(claim["claim_id"])
    depart, back, sent = _d(claim["depart"]), _d(claim["return"]), _d(claim["submitted"])
    rates = {k.upper(): float(v) for k, v in claim.get("fx_to_aed", {}).items()}
    rates.setdefault("AED", 1.0)

    days_after = (sent - back).days
    if days_after > CLAIM_DAYS_MAX:
        report.blocked = f"Submitted {days_after} days after return; claims after {CLAIM_DAYS_MAX} days are not paid"
        report.notes.append(f"{report.blocked} (HR-POL-04 4.1).")
    elif days_after > CLAIM_DAYS:
        report.notes.append(f"Submitted {days_after} days after return, later than the {CLAIM_DAYS} days asked for "
                            f"(HR-POL-04 4.1). It is still within {CLAIM_DAYS_MAX} days, so it is paid.")

    days = trip_days(claim)
    rate = ALLOWANCE_GCC if claim["within_gcc"] else ALLOWANCE_OTHER
    where = "within the GCC" if claim["within_gcc"] else "outside the GCC"
    report.lines.append(Line(f"Daily allowance, {days} days {where}", days * rate, days * rate, "allowance",
                             "HR-POL-04 3.1", f"{days} x AED {rate}"))

    for r in receipts:
        report.lines.append(_receipt_line(r, depart, back, rates))

    if any(r.kind == "hotel" for r in receipts):
        report.notes.append(f"Hotels are capped at AED {HOTEL_CAP:,} a night. HR-POL-04 3.2 allows AED 1,800 in "
                            "cities listed in its Annex B, but that annex isn't published, so the higher cap can't "
                            "be applied to any city yet.")
    return report


def _receipt_line(r: Receipt, depart: date, back: date, rates: dict[str, float]) -> Line:
    name = f"{r.file} ({r.merchant or 'merchant not read'})"
    missing = [k for k, v in (("total", r.total), ("currency", r.currency),
                              ("date", r.arrival if r.kind == "hotel" else r.date)) if v in (None, "")]
    if r.kind == "hotel" and not r.departure:
        missing.append("departure date")
    if missing:
        return Line(name, 0.0, 0.0, "check", "HR-POL-04 4.1",
                    f"Couldn't read the {', '.join(missing)} from the receipt; HR checks it by hand")
    if r.currency.upper() not in rates:
        return Line(name, 0.0, 0.0, "check", "HR-POL-04 3.2",
                    f"Receipt is in {r.currency}, and the claim gives no exchange rate for it")
    aed = round(r.total * rates[r.currency.upper()], 2)
    fx = "" if r.currency.upper() == "AED" else f" ({r.currency} {r.total:,.2f} at {rates[r.currency.upper()]})"

    if r.kind == "hotel":
        start, end = _d(r.arrival), _d(r.departure)
        if start < depart or end > back:
            return Line(name, aed, 0.0, "not_paid", "HR-POL-04 3.2",
                        f"Stay {r.arrival} to {r.departure} is outside the trip ({depart} to {back}){fx}")
        nights = (end - start).days
        if nights <= 0:
            return Line(name, aed, 0.0, "check", "HR-POL-04 3.2", "Arrival and departure dates don't make a stay")
        per_night = aed / nights
        cap = HOTEL_CAP * nights
        if aed > cap:
            return Line(name, aed, float(cap), "capped", "HR-POL-04 3.2",
                        f"{nights} nights at AED {per_night:,.2f} a night{fx}; paid up to AED {HOTEL_CAP:,} a night")
        return Line(name, aed, aed, "paid", "HR-POL-04 3.2",
                    f"{nights} nights at AED {per_night:,.2f} a night{fx}, within AED {HOTEL_CAP:,}")

    when = _d(r.date)
    if when < depart or when > back:
        return Line(name, aed, 0.0, "not_paid", "HR-POL-04 3.1", f"Dated {r.date}, outside the trip{fx}")
    return Line(name, aed, 0.0, "not_paid", "HR-POL-04 3.1",
                f"Meals and local transport are covered by the daily allowance{fx}")
