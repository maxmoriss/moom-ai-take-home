import pytest

from app.services.model_json import ModelResponseError, parse_model_json

EXPECTED = {"doc_type": "pay_stub", "confidence": 0.92}


@pytest.mark.parametrize(
    "reply",
    [
        '{"doc_type": "pay_stub", "confidence": 0.92}',
        '  \n{"doc_type": "pay_stub", "confidence": 0.92}\n',
        '```json\n{"doc_type": "pay_stub", "confidence": 0.92}\n```',
        '```JSON\n{"doc_type": "pay_stub", "confidence": 0.92}\n```',
        '```\n{"doc_type": "pay_stub", "confidence": 0.92}\n```',
        '````json\n{"doc_type": "pay_stub", "confidence": 0.92}\n````',
        '```json{"doc_type": "pay_stub", "confidence": 0.92}```',
        '```json\n{"doc_type": "pay_stub", "confidence": 0.92}',
        'Here is the classification:\n\n```json\n{\n  "doc_type": "pay_stub",\n  "confidence": 0.92\n}\n```',
        'Sure! Based on the employer name and pay period, this is a pay stub.\n'
        '```json\n{"doc_type": "pay_stub", "confidence": 0.92}\n```\n'
        "Let me know if you need anything else.",
        'The document is a pay stub. {"doc_type": "pay_stub", "confidence": 0.92}',
        '{"doc_type": "pay_stub", "confidence": 0.92}\n\nI chose pay_stub because of the pay period.',
    ],
)
def test_parses_realistic_replies(reply):
    assert parse_model_json(reply) == EXPECTED


def test_keeps_braces_inside_string_values():
    reply = '```json\n{"summary": "Letter says {see attached}", "pages": 2}\n```'
    assert parse_model_json(reply) == {"summary": "Letter says {see attached}", "pages": 2}


def test_keeps_nested_objects():
    reply = 'Result:\n{"employer": {"name": "ACME", "ein": null}, "gross_pay": "2400.00"}'
    assert parse_model_json(reply) == {
        "employer": {"name": "ACME", "ein": None},
        "gross_pay": "2400.00",
    }


def test_takes_the_first_fenced_object_when_there_are_several():
    reply = '```json\n{"doc_type": "pay_stub"}\n```\nor maybe\n```json\n{"doc_type": "w2"}\n```'
    assert parse_model_json(reply) == {"doc_type": "pay_stub"}


def test_skips_a_fence_without_json_and_uses_the_next_one():
    reply = '```text\nno json here\n```\n```json\n{"doc_type": "w2"}\n```'
    assert parse_model_json(reply) == {"doc_type": "w2"}


def test_prefers_the_fenced_object_over_a_template_in_the_preamble():
    reply = 'Use the format {"doc_type": "<type>"}.\n```json\n{"doc_type": "w2", "confidence": 0.9}\n```'
    assert parse_model_json(reply) == {"doc_type": "w2", "confidence": 0.9}


@pytest.mark.parametrize(
    "reply",
    [
        '{"summary": "The letter includes ```{}```.", "pages": 1}',
        'Result:\n{"summary": "The letter includes ```{}```.", "pages": 1}\nHope this helps.',
    ],
)
def test_a_fence_inside_a_string_is_not_a_fence(reply):
    assert parse_model_json(reply) == {
        "summary": "The letter includes ```{}```.",
        "pages": 1,
    }


@pytest.mark.parametrize(
    "reply",
    [
        '{"employer": {"name": "ACME", "ein": null}, "gross_pay": "24',
        '```json\n{"employer": {"name": "ACME", "ein": null}, "gross_pay": "24',
        '{"pages": [1, 2]], "employer": {"name": "ACME"}}',
        '```json\n{"pages": [1, 2]], "employer": {"name": "ACME"}}\n```',
        '{"employer": "ACME"}}, "gross_pay": {"amount": "2400.00"}}',
    ],
)
def test_a_broken_value_never_yields_a_nested_object(reply):
    with pytest.raises(ModelResponseError):
        parse_model_json(reply)


@pytest.mark.parametrize(
    "reply",
    [
        '[{"field": "employer", "value": "ACME"}, {"field": "gross_pay", "value": "2400.00"}]',
        '```json\n[{"employer": "ACME"}]\n```',
        'Here you go: [{"employer": "ACME"}]',
        '[{"employer": "ACME"}, {"gross_pay": "24',
        '[{"employer": "ACME"}}, {"gross_pay": "2400.00"}]',
    ],
)
def test_array_replies_never_yield_an_element(reply):
    with pytest.raises(ModelResponseError):
        parse_model_json(reply)


@pytest.mark.parametrize(
    "reply",
    [
        'Format {like this} was requested: {"doc_type": "pay_stub", "confidence": 0.92}',
        '[Note] classification follows: {"doc_type": "w2", "confidence": 0.9}',
        "Draft: {'doc_type': 'w2'}\nFinal: {\"doc_type\": \"w2\", \"confidence\": 0.9}",
    ],
)
def test_ambiguous_unfenced_replies_raise_rather_than_guess(reply):
    with pytest.raises(ModelResponseError):
        parse_model_json(reply)


@pytest.mark.parametrize(
    "reply",
    [
        "",
        None,
        "   ",
        "I'm sorry, I can't determine the document type.",
        '["pay_stub", 0.92]',
        "```json\n```",
        '```json\n{"doc_type": "pay_stub", "confidence": \n```',
        "pay_stub",
        "{" * 50,
        "{'doc_type': 'w2', 'confidence': 0.9}",
        '{"doc_type": "w2", "confidence": 0.9,}',
    ],
)
def test_raises_when_there_is_no_object(reply):
    with pytest.raises(ModelResponseError):
        parse_model_json(reply)
