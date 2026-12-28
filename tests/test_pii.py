"""Lab 13 PII masking: which spans are masked, what is kept, and what happens when the service is down."""
from hr.workflow import pii

MESSAGE = ("Hi, I'm Danish Gaba (EMP-0001). Please call me on +971 50 123 4567 or mail danish.test@example.com. "
           "I need 3 days of annual leave from 5 January 2027.")

# What Azure Language returned for MESSAGE in the Foundry playground (28 Dec 2026).
PLAYGROUND_ENTITIES = [
    {"text": "Danish Gaba", "category": "Person", "offset": 8, "length": 11, "confidenceScore": 0.98},
    {"text": "+971 50 123 4567", "category": "PhoneNumber", "offset": 50, "length": 16, "confidenceScore": 1.0},
    {"text": "danish.test@example.com", "category": "Email", "offset": 75, "length": 23, "confidenceScore": 0.8},
    {"text": "5 January 2027", "category": "DateTime", "offset": 135, "length": 14, "confidenceScore": 0.99},
]


class _Token:
    token = "test-token"


class _Credential:
    def get_token(self, scope):
        assert scope == pii.SCOPE
        return _Token()


def _service(entities, calls=None):
    def post(url, headers, body):
        if calls is not None:
            calls.append((url, headers, body))
        return {"results": {"documents": [{"id": "1", "entities": entities}], "errors": []}}
    return post


def _down(url, headers, body):
    raise OSError("connection refused")


def test_masks_name_phone_email_and_id_but_keeps_the_dates():
    calls = []
    out = pii.PiiMasker("https://res.services.ai.azure.com", _Credential(), post=_service(PLAYGROUND_ENTITIES, calls))
    masked = out.mask_sync(MESSAGE)
    assert masked.text == ("Hi, I'm [PERSON] ([EMPLOYEE_ID]). Please call me on [PHONE] or mail [EMAIL]. "
                           "I need 3 days of annual leave from 5 January 2027.")
    assert masked.found == {"[PERSON]": 1, "[PHONE]": 1, "[EMAIL]": 1, "[EMPLOYEE_ID]": 1}
    assert masked.source == "language"
    url, headers, body = calls[0]
    assert url == "https://res.services.ai.azure.com/language/:analyze-text?api-version=2024-11-01"
    assert headers["Authorization"] == "Bearer test-token"
    assert "DateTime" not in body["parameters"]["piiCategories"]
    assert body["parameters"]["stringIndexType"] == "UnicodeCodePoint"


def test_falls_back_to_patterns_when_the_service_is_down():
    masked = pii.PiiMasker("https://res.services.ai.azure.com", _Credential(), post=_down).mask_sync(MESSAGE)
    assert masked.source == "fallback"
    assert "[PHONE]" in masked.text and "[EMAIL]" in masked.text and "[EMPLOYEE_ID]" in masked.text
    assert "5 January 2027" in masked.text and "3 days" in masked.text
    assert "Danish Gaba" in masked.text            # names need the service; the trace says fallback was used


def test_patterns_leave_iso_dates_and_day_counts_alone():
    text, found = pii.apply_patterns("Leave 2027-01-05 to 2027-01-07, 3 days, ref LR-02244", emails_and_phones=True)
    assert text == "Leave 2027-01-05 to 2027-01-07, 3 days, ref LR-02244"
    assert not found


def test_overlapping_entities_keep_the_first_span():
    text, found = pii.apply_entities("Mail Ann Lee at ann@x.com", [
        {"category": "Person", "offset": 5, "length": 7},
        {"category": "Person", "offset": 9, "length": 3},
        {"category": "Email", "offset": 16, "length": 9}])
    assert text == "Mail [PERSON] at [EMAIL]"
    assert found == {"[PERSON]": 1, "[EMAIL]": 1}


def test_off_switch_and_endpoint_from_the_project(monkeypatch):
    monkeypatch.setenv("PII_MASKING", "off")
    assert pii.PiiMasker.from_env().mask_sync(MESSAGE).text == MESSAGE
    monkeypatch.delenv("LANGUAGE_ENDPOINT", raising=False)
    monkeypatch.setenv("FOUNDRY_PROJECT_ENDPOINT", "https://res.services.ai.azure.com/api/projects/proj")
    assert pii.language_endpoint() == "https://res.services.ai.azure.com"
