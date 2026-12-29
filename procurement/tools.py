"""Lab 15: read-only procurement figures for other agents.

The original procurement agent's tools run on a developer's machine, so nothing answers them when the agent is
called over A2A. These three run online. They read a snapshot of the synthetic procurement-genai data, computed
with the same definitions as its KPI views (spend = PO value, cancelled POs excluded).

There is no tool that changes anything, and no HR data.
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Literal, Optional

Category = Literal["IT Hardware", "Medical Supplies", "Facilities", "Professional Services", "Logistics",
                   "Office Supplies"]
Metric = Literal["spend_aed", "on_time_pct", "otif_pct", "avg_delay_days", "rejection_pct", "contract_coverage_pct"]
GroupBy = Literal["category", "department", "month", "contract_status"]


@lru_cache
def data() -> dict:
    return json.loads((Path(__file__).parent / "snapshot.json").read_text(encoding="utf-8"))


def rank_suppliers(metric: Metric, order: Literal["highest", "lowest"], category: Optional[Category] = None,
                   limit: int = 5) -> dict:
    rows = [s for s in data()["suppliers"] if category in (None, s["category"])]
    # Two sorts, so equal values always come out in supplier ID order.
    rows = sorted(sorted(rows, key=lambda s: s["supplier_id"]), key=lambda s: s[metric], reverse=order == "highest")
    limit = max(1, min(limit, 20))
    return {"metric": metric, "order": order, "category": category or "all", "period": data()["period"],
            "suppliers_in_scope": len(rows), "suppliers": rows[:limit]}


def spend_totals(group_by: GroupBy) -> dict:
    return {"group_by": group_by, "period": data()["period"], "total_spend_aed": data()["total_spend_aed"],
            "rows": data()["spend"][group_by]}


def contract_terms(supplier_id: Optional[str] = None, category: Optional[Category] = None,
                   status: Literal["active", "expired", "any"] = "active", expiring_before: Optional[str] = None,
                   limit: int = 10) -> dict:
    rows = [c for c in data()["contracts"]
            if supplier_id in (None, "", c["supplier_id"]) and category in (None, c["category"])
            and status in ("any", c["status"]) and (not expiring_before or c["end_date"] < expiring_before)]
    rows.sort(key=lambda c: (c["end_date"], c["contract_id"]))
    limit = max(1, min(limit, 50))
    return {"matching_contracts": len(rows), "contracts": rows[:limit],
            "note": "late_penalty_pct_per_week null means the contract has no late-delivery penalty."}
