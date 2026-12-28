"""Lab 14: sample travel receipts (PDF) and the expense claims they belong to.

Two trips for Danish Gaba (EMP-0032), with planted problems for the HR-POL-04 checks:

  TRV-001 Dubai, 10-12 Nov 2026 (GCC)       hotel under the cap, a taxi receipt (covered by the daily allowance)
  TRV-002 London, 4-9 Oct 2026 (outside GCC) hotel over AED 1,200 a night, a dinner receipt (covered by the
                                             allowance), a hotel night before the trip, claim sent 45 days late

All merchants are fictional. Run: python scripts/generate_receipts.py
"""
from __future__ import annotations

import json
from pathlib import Path

from reportlab.lib.units import mm
from reportlab.pdfgen import canvas

OUT = Path("data/receipts")

RECEIPTS = {
    "R1-dubai-hotel.pdf": {
        "title": "Creek Harbour Business Hotel", "lines_top": ["Dubai Creek Harbour, Dubai, UAE", "TRN 100398765400003"],
        "meta": [("Guest", "Mr Danish Gaba"), ("Room", "1412"), ("Arrival", "10/11/2026"), ("Departure", "12/11/2026"),
                 ("Invoice no.", "CHB-55821"), ("Date", "12/11/2026")],
        "items": [("Room charge 10/11/2026", "980.00"), ("Room charge 11/11/2026", "980.00"),
                  ("Tourism Dirham fee x2", "30.00"), ("VAT 5%", "98.00")],
        "total": ("Total AED", "2,088.00"), "foot": "Paid by card ****4417. Thank you for staying with us.",
    },
    "R2-dubai-taxi.pdf": {
        "title": "Gulf Line Taxi", "lines_top": ["Dubai, UAE", "Vehicle D-48213"],
        "meta": [("Date", "12/11/2026"), ("Time", "17:42"), ("From", "Creek Harbour"), ("To", "DXB Terminal 3")],
        "items": [("Fare", "72.00"), ("Airport surcharge", "13.00")],
        "total": ("Total AED", "85.00"), "foot": "Paid cash. Have a safe flight.",
    },
    "R3-london-hotel.pdf": {
        "title": "Southbank Riverside Hotel", "lines_top": ["Belvedere Road, London SE1, United Kingdom", "VAT reg. GB 284 1937 06"],
        "meta": [("Guest", "Mr Danish Gaba"), ("Room", "618"), ("Arrival", "04/10/2026"), ("Departure", "09/10/2026"),
                 ("Folio", "SRH-200744"), ("Date", "09/10/2026")],
        "items": [("Accommodation 5 nights @ 265.00", "1,325.00"), ("VAT 20%", "265.00")],
        "total": ("Total GBP", "1,590.00"), "foot": "Settled by card ****4417.",
    },
    "R4-london-dinner.pdf": {
        "title": "The Copper Kettle Brasserie", "lines_top": ["Waterloo Road, London SE1", "VAT reg. GB 377 2210 41"],
        "meta": [("Date", "07/10/2026"), ("Table", "12"), ("Covers", "1")],
        "items": [("Grilled sea bass", "26.50"), ("Seasonal vegetables", "6.90"), ("Sparkling water", "4.50"),
                  ("Sticky toffee pudding", "8.95"), ("Service 12.5%", "5.86"), ("VAT included", "")],
        "total": ("Total GBP", "52.71"), "foot": "Thank you for dining with us.",
    },
    "R5-heathrow-hotel.pdf": {
        "title": "Heathrow Gateway Hotel", "lines_top": ["Bath Road, Hounslow TW6, United Kingdom", "VAT reg. GB 401 8862 19"],
        "meta": [("Guest", "Mr Danish Gaba"), ("Room", "233"), ("Arrival", "02/10/2026"), ("Departure", "03/10/2026"),
                 ("Folio", "HGH-91350"), ("Date", "03/10/2026")],
        "items": [("Accommodation 1 night", "157.50"), ("VAT 20%", "31.50")],
        "total": ("Total GBP", "189.00"), "foot": "Settled by card ****4417.",
    },
}

CLAIMS = [
    {"claim_id": "TRV-001", "employee_id": "EMP-0032", "destination": "Dubai", "within_gcc": True,
     "depart": "2026-11-10", "return": "2026-11-12", "submitted": "2026-11-20", "fx_to_aed": {"AED": 1.0},
     "receipts": ["R1-dubai-hotel.pdf", "R2-dubai-taxi.pdf"]},
    {"claim_id": "TRV-002", "employee_id": "EMP-0032", "destination": "London", "within_gcc": False,
     "depart": "2026-10-04", "return": "2026-10-09", "submitted": "2026-11-23", "fx_to_aed": {"GBP": 4.65},
     "receipts": ["R3-london-hotel.pdf", "R4-london-dinner.pdf", "R5-heathrow-hotel.pdf"]},
]


def draw(path: Path, r: dict) -> None:
    width = 80 * mm
    height = (70 + 6 * (len(r["meta"]) + len(r["items"]))) * mm
    c = canvas.Canvas(str(path), pagesize=(width, height))
    y = height - 12 * mm
    c.setFont("Helvetica-Bold", 12)
    c.drawCentredString(width / 2, y, r["title"])
    c.setFont("Helvetica", 7.5)
    for line in r["lines_top"]:
        y -= 4.5 * mm
        c.drawCentredString(width / 2, y, line)
    y -= 7 * mm
    c.setFont("Helvetica", 8.5)
    for k, v in r["meta"]:
        c.drawString(6 * mm, y, f"{k}:")
        c.drawRightString(width - 6 * mm, y, v)
        y -= 5 * mm
    y -= 2 * mm
    c.line(6 * mm, y, width - 6 * mm, y)
    y -= 6 * mm
    for k, v in r["items"]:
        c.drawString(6 * mm, y, k)
        c.drawRightString(width - 6 * mm, y, v)
        y -= 5 * mm
    y -= 1 * mm
    c.line(6 * mm, y, width - 6 * mm, y)
    y -= 6 * mm
    c.setFont("Helvetica-Bold", 10)
    c.drawString(6 * mm, y, r["total"][0])
    c.drawRightString(width - 6 * mm, y, r["total"][1])
    y -= 9 * mm
    c.setFont("Helvetica-Oblique", 7)
    c.drawCentredString(width / 2, y, r["foot"])
    c.drawCentredString(width / 2, 5 * mm, "Sample receipt for a demonstration project. Not a real business.")
    c.save()


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for name, r in RECEIPTS.items():
        draw(OUT / name, r)
    (OUT / "claims.json").write_text(json.dumps(CLAIMS, indent=2) + "\n")
    print(f"Wrote {len(RECEIPTS)} receipts and {len(CLAIMS)} claims to {OUT}/")


if __name__ == "__main__":
    main()
