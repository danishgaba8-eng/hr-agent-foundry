# Lab 14: Travel receipts checked against HR-POL-04

An employee sends receipts, and the claim is checked against the travel policy. Reading, deciding and explaining are
three separate steps, and only the last one uses a language model:

```
receipt PDF
  -> reader.py   Document Intelligence (prebuilt-receipt): merchant, dates, total, currency
  -> rules.py    HR-POL-04 in plain Python: what is paid, and the clause for each line
  -> --explain   gpt-4.1-mini writes a note to the employee from the decided lines only (optional)
```

Document Intelligence runs on the existing Foundry resource, so no new resource or key was needed.

## Run it

```bash
az login
uv sync --group workflow
uv run python -m hr.expenses                      # every sample claim
uv run python -m hr.expenses TRV-002 --explain    # one claim, plus the note
```

Each reading is saved in `data/receipts/extracted/`, so a second run doesn't call the service again.
`--refresh` reads the receipts afresh.

## The two sample claims

The receipts are generated ([scripts/generate_receipts.py](../scripts/generate_receipts.py)); all merchants are
fictional.

**TRV-001, Dubai, 10-12 Nov 2026: AED 3,888.00**

| Item | Claimed | Paid | Why |
|---|---|---|---|
| Daily allowance, 3 days in the GCC | 1,800.00 | 1,800.00 | 3 x AED 600 (HR-POL-04 3.1) |
| Hotel, 2 nights | 2,088.00 | 2,088.00 | AED 1,044 a night, under the 1,200 cap (3.2) |
| Taxi | 85.00 | 0.00 | Local transport is in the daily allowance (3.1) |

**TRV-002, London, 4-9 Oct 2026: AED 11,400.00**

| Item | Claimed | Paid | Why |
|---|---|---|---|
| Daily allowance, 6 days outside the GCC | 5,400.00 | 5,400.00 | 6 x AED 900 (3.1) |
| Hotel, 5 nights, GBP 1,590.00 | 7,393.50 | 6,000.00 | AED 1,478.70 a night, capped at 1,200 (3.2) |
| Dinner, GBP 52.71 | 245.10 | 0.00 | Meals are in the daily allowance (3.1) |
| Heathrow hotel, 2-3 Oct, GBP 189.00 | 878.85 | 0.00 | The night before the trip (3.2) |

Amounts in pounds use the claim's rate, 4.65. It was submitted 45 days after return: later than the 30 days asked for, but still payable (4.1).

Both totals were confirmed on a live run with the real service (28 Dec 2026), and `tests/test_expenses.py` checks the
same lines.

## Details that matter

- **Day before month.** `10/11/2026` can be read as 11 October. The request asks for the `en-GB` locale.
- **Nothing is guessed.** If the total, currency or a date can't be read, the line is marked for HR to check by
  hand and pays nothing. The same goes for a currency without an exchange rate in the claim.
- **The model only gets decided lines.** At first its note mentioned a manual check that didn't exist. The input now
  says "For HR to check by hand: none", so there is no gap to fill.
- The receipt playground in the Foundry portal needs Content Understanding, which isn't available in UAE North. The
  code calls Document Intelligence directly.

## Gaps found in the policy

Turning a policy into code shows where it is unclear. Two questions for the policy owner:

1. **Annex B is missing.** Clause 3.2 allows AED 1,800 a night in cities "listed in Annex B", but HR-POL-04 has no such
   annex. (HR-POL-02 has an Annex B, but it holds salary bands.) Until it exists, every hotel is capped at AED 1,200 and
   the report says so.
2. **Days 31 to 60 are not covered.** Clause 4.1 asks for claims within 30 days and refuses them after 60. It doesn't
   say what happens in between. The code pays them and notes that they were late.

## Cost

Document Intelligence bills per page. The five sample receipts are one page each and are read once.
