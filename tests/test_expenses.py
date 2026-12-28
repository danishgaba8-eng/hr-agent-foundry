"""Lab 14: HR-POL-04 checks on travel claims, and turning Document Intelligence output into receipts."""
import json
from pathlib import Path

from hr.expenses import reader
from hr.expenses.__main__ import explain_input
from hr.expenses.rules import Receipt, check_claim

CLAIMS = {c["claim_id"]: c for c in json.loads(Path("data/receipts/claims.json").read_text())}

RECEIPTS = {
    "R1-dubai-hotel.pdf": Receipt("R1-dubai-hotel.pdf", "hotel", "Creek Harbour Business Hotel", "2026-11-12",
                                  "2026-11-10", "2026-11-12", 2088.0, "AED"),
    "R2-dubai-taxi.pdf": Receipt("R2-dubai-taxi.pdf", "other", "Gulf Line Taxi", "2026-11-12", None, None, 85.0, "AED"),
    "R3-london-hotel.pdf": Receipt("R3-london-hotel.pdf", "hotel", "Southbank Riverside Hotel", "2026-10-09",
                                   "2026-10-04", "2026-10-09", 1590.0, "GBP"),
    "R4-london-dinner.pdf": Receipt("R4-london-dinner.pdf", "other", "The Copper Kettle Brasserie", "2026-10-07",
                                    None, None, 52.71, "GBP"),
    "R5-heathrow-hotel.pdf": Receipt("R5-heathrow-hotel.pdf", "hotel", "Heathrow Gateway Hotel", "2026-10-03",
                                     "2026-10-02", "2026-10-03", 189.0, "GBP"),
}


def _report(claim_id, **changes):
    claim = {**CLAIMS[claim_id], **changes}
    return check_claim(claim, [RECEIPTS[n] for n in claim["receipts"]])


def _status(report):
    return [(l.status, l.paid_aed) for l in report.lines]


def test_dubai_claim_pays_allowance_and_hotel_but_not_the_taxi():
    r = _report("TRV-001")
    assert _status(r) == [("allowance", 1800), ("paid", 2088.0), ("not_paid", 0.0)]
    assert r.total_paid == 3888.0
    assert "covered by the daily allowance" in r.lines[2].reason


def test_london_claim_caps_the_hotel_and_drops_the_night_before_the_trip():
    r = _report("TRV-002")
    assert _status(r) == [("allowance", 5400), ("capped", 6000.0), ("not_paid", 0.0), ("not_paid", 0.0)]
    assert r.lines[1].claimed_aed == 7393.5 and "1,478.70 a night" in r.lines[1].reason
    assert "outside the trip" in r.lines[3].reason
    assert r.total_paid == 11400.0
    assert any("45 days" in n and "still within 60" in n for n in r.notes)
    assert any("Annex B" in n for n in r.notes)


def test_claim_after_60_days_is_not_paid():
    r = _report("TRV-002", submitted="2026-12-15")
    assert r.blocked and r.total_paid == 0.0


def test_unreadable_receipt_and_unknown_currency_go_to_hr():
    claim = CLAIMS["TRV-001"]
    r = check_claim(claim, [Receipt("blurry.jpg", "other", None, None, None, None, None, None),
                            Receipt("usd.pdf", "other", "Shop", "2026-11-11", None, None, 10.0, "USD")])
    assert [l.status for l in r.lines[1:]] == ["check", "check"]
    assert "total, currency, date" in r.lines[1].reason and "no exchange rate" in r.lines[2].reason


# The shape Document Intelligence returns for prebuilt-receipt (fields trimmed to the ones the code reads).
HOTEL_RESULT = {
    "content": "Southbank Riverside Hotel ... Total GBP 1,590.00",
    "documents": [{"docType": "receipt.hotel", "confidence": 0.98, "fields": {
        "MerchantName": {"type": "string", "valueString": "Southbank Riverside Hotel"},
        "ArrivalDate": {"type": "date", "valueDate": "2026-10-04"},
        "DepartureDate": {"type": "date", "valueDate": "2026-10-09"},
        "Total": {"type": "currency", "valueCurrency": {"amount": 1590.0}},
    }}],
}


def test_reader_maps_fields_and_finds_the_currency_on_the_receipt():
    r = reader.receipt_from_result("R3-london-hotel.pdf", HOTEL_RESULT)
    assert (r.kind, r.merchant, r.arrival, r.departure, r.total, r.currency) == (
        "hotel", "Southbank Riverside Hotel", "2026-10-04", "2026-10-09", 1590.0, "GBP")


def test_reader_leaves_missing_fields_empty():
    r = reader.receipt_from_result("x.pdf", {"content": "", "documents": [{"docType": "receipt", "fields": {}}]})
    assert (r.kind, r.total, r.currency, r.date) == ("other", None, None, None)
    assert reader.receipt_from_result("y.pdf", {"documents": []}).merchant is None


def test_reader_uses_the_saved_result_instead_of_calling_the_service(tmp_path):
    (tmp_path / "R3-london-hotel.pdf.json").write_text(json.dumps(HOTEL_RESULT))

    class NoCalls(reader.ReceiptReader):
        def analyze(self, path):
            raise AssertionError("should use the saved result")

    r = NoCalls("https://res", None, tmp_path).read(Path("R3-london-hotel.pdf"))
    assert r.total == 1590.0


def test_model_is_told_when_there_is_nothing_to_check_by_hand():
    assert explain_input("x", _report("TRV-002")).endswith("For HR to check by hand: none")
    r = check_claim(CLAIMS["TRV-001"], [Receipt("blurry.jpg")])
    assert "blurry.jpg" in explain_input("x", r).splitlines()[-1]
