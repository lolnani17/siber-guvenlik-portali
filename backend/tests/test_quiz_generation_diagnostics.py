import json
from types import SimpleNamespace
from uuid import uuid4

import pytest

from app.quizzes.practice import (
    _generated_quiz_response_format,
    _validate_generated_response,
)
from app.quizzes.schemas import PracticeDifficulty

TOPIC = "SQL injection prevention"
EVIDENCE = "Parameterized queries bind input separately from SQL syntax."
CHUNK_TEXT = f"{EVIDENCE} This prevents untrusted values from changing query structure."


def _response(document_id, chunk_id):
    return {
        "questions": [
            {
                "prompt": f"Question {i}",
                "options": [{"id": key, "text": f"Choice {key}"} for key in "abcd"],
                "correct_option_id": "b",
                "explanation": "Use parameterized statements.",
                "topic": TOPIC,
                "difficulty": "easy",
                "sources": [{
                    "document_id": str(document_id),
                    "chunk_id": str(chunk_id),
                    "evidence_quote": EVIDENCE,
                }],
            }
            for i in range(5)
        ]
    }


def _context():
    document_id, chunk_id = uuid4(), uuid4()
    chunk = SimpleNamespace(document_id=document_id, chunk_id=chunk_id)
    actual = {chunk_id: {"content": CHUNK_TEXT}}
    return document_id, chunk_id, [chunk], actual


def _validate(text, chunks, actual):
    return _validate_generated_response(
        text,
        question_count=5,
        topic=TOPIC,
        difficulty=PracticeDifficulty.EASY,
        chunks=chunks,
        actual=actual,
    )


def test_quiz_validation_diagnostics_identify_json_failure_without_logging_response(monkeypatch):
    events = []
    monkeypatch.setattr(
        "app.quizzes.practice.logger.warning",
        lambda event, **fields: events.append((event, fields)),
    )
    marker = "SENSITIVE_MODEL_RESPONSE_MARKER"

    with pytest.raises(ValueError):
        _validate_generated_response(
            f"not json {marker}",
            question_count=5,
            topic=TOPIC,
            difficulty=PracticeDifficulty.EASY,
            chunks=[],
            actual={},
            provider_model="gemini/gemini-3.5-flash",
            finish_reason="length",
        )

    assert events[0][0] == "practice_quiz_validation_failed"
    assert events[0][1]["stage"] == "json_parsing"
    assert events[0][1]["category"] == "invalid_json"
    assert events[0][1]["response_length"] == len(f"not json {marker}")
    assert events[0][1]["empty"] is False
    assert {"position", "line", "column"} <= events[0][1].keys()
    assert events[0][1]["provider_model"] == "gemini/gemini-3.5-flash"
    assert events[0][1]["finish_reason"] == "length"
    assert marker not in repr(events)


def test_quiz_validation_diagnostics_sanitize_schema_fields(monkeypatch):
    events = []
    monkeypatch.setattr(
        "app.quizzes.practice.logger.warning",
        lambda event, **fields: events.append((event, fields)),
    )
    document_id, chunk_id, chunks, actual = _context()
    response = _response(document_id, chunk_id)
    marker = "SENSITIVE_UNEXPECTED_FIELD_MARKER"
    response["questions"][0][marker] = "private content"

    with pytest.raises(ValueError):
        _validate(json.dumps(response), chunks, actual)

    event, fields = events[0]
    assert event == "practice_quiz_validation_failed"
    assert fields["stage"] == "schema_validation"
    assert fields["category"] == "schema_mismatch"
    assert fields["question_indexes"] == [0]
    assert "questions.index.other" in fields["fields"]
    assert marker not in repr(events)
    assert "private content" not in repr(events)


def test_quiz_validation_diagnostics_report_count_only(monkeypatch):
    events = []
    monkeypatch.setattr(
        "app.quizzes.practice.logger.warning",
        lambda event, **fields: events.append((event, fields)),
    )
    document_id, chunk_id, chunks, actual = _context()
    response = _response(document_id, chunk_id)
    response["questions"].pop()

    with pytest.raises(ValueError):
        _validate(json.dumps(response), chunks, actual)

    assert events[0][1] == {
        "stage": "question_count",
        "category": "count_mismatch",
        "expected_count": 5,
        "actual_count": 4,
    }


@pytest.mark.parametrize(
    ("mutation", "stage", "category"),
    [
        ("source", "source_reference", "source_not_retrieved"),
        ("evidence", "source_evidence", "evidence_not_in_chunk"),
    ],
)
def test_quiz_validation_diagnostics_distinguish_course_source_failures(
    monkeypatch, mutation, stage, category
):
    events = []
    monkeypatch.setattr(
        "app.quizzes.practice.logger.warning",
        lambda event, **fields: events.append((event, fields)),
    )
    document_id, chunk_id, chunks, actual = _context()
    response = _response(document_id, chunk_id)
    if mutation == "source":
        response["questions"][0]["sources"][0]["chunk_id"] = str(uuid4())
    else:
        response["questions"][0]["sources"][0]["evidence_quote"] = (
            "A fabricated evidence quote with sufficient length."
        )

    with pytest.raises(ValueError):
        _validate(json.dumps(response), chunks, actual)

    assert events[0][1]["stage"] == stage
    assert events[0][1]["category"] == category
    assert events[0][1]["question_index"] == 0
    assert str(document_id) not in repr(events)
    assert str(chunk_id) not in repr(events)
    assert EVIDENCE not in repr(events)


def test_quiz_validation_diagnostics_accept_valid_synthetic_result(monkeypatch):
    events = []
    monkeypatch.setattr(
        "app.quizzes.practice.logger.warning",
        lambda event, **fields: events.append((event, fields)),
    )
    document_id, chunk_id, chunks, actual = _context()

    result = _validate(json.dumps(_response(document_id, chunk_id)), chunks, actual)

    assert len(result) == 5
    assert events == []


def test_valid_complete_json_fence_is_accepted_without_changing_validation():
    document_id, chunk_id, chunks, actual = _context()
    payload = json.dumps(_response(document_id, chunk_id))

    result = _validate(f"```json\n{payload}\n```", chunks, actual)

    assert len(result) == 5


@pytest.mark.parametrize(
    ("text", "category"),
    [
        ('{"questions": [', "truncated_json"),
        ("Here is your quiz:\n{}", "invalid_json"),
        ("", "empty_response"),
        ("```json\n{}\n```\nextra", "invalid_json"),
    ],
)
def test_json_parser_rejects_truncated_prose_empty_and_multiple_payloads(monkeypatch, text, category):
    events = []
    monkeypatch.setattr(
        "app.quizzes.practice.logger.warning",
        lambda event, **fields: events.append((event, fields)),
    )

    with pytest.raises(ValueError):
        _validate(text, [], {})

    assert events[0][1]["stage"] == "json_parsing"
    assert events[0][1]["category"] == category
    assert events[0][1]["response_length"] == len(text)
    assert events[0][1]["empty"] is (not text)
    if text:
        assert text not in repr(events)


def test_json_schema_requires_requested_count_four_options_and_course_sources():
    document_id, chunk_id, chunks, _ = _context()
    response_format = _generated_quiz_response_format(5, chunks)
    schema = response_format["response_schema"]
    question = schema["properties"]["questions"]["items"]
    options = question["properties"]["options"]
    sources = question["properties"]["sources"]

    assert response_format["type"] == "json_object"
    assert schema["properties"]["questions"]["minItems"] == 5
    assert schema["properties"]["questions"]["maxItems"] == 5
    assert options["minItems"] == options["maxItems"] == 4
    assert sources["minItems"] == 1
    assert sources["items"]["properties"]["document_id"]["enum"] == [str(document_id)]
    assert sources["items"]["properties"]["chunk_id"]["enum"] == [str(chunk_id)]
    assert {"document_id", "chunk_id", "evidence_quote"} == set(
        sources["items"]["required"]
    )


@pytest.mark.parametrize("mutation", ["option_count", "missing_source_id", "unretrieved_source_id"])
def test_invalid_question_shape_or_source_still_fails_closed(monkeypatch, mutation):
    events = []
    monkeypatch.setattr(
        "app.quizzes.practice.logger.warning",
        lambda event, **fields: events.append((event, fields)),
    )
    document_id, chunk_id, chunks, actual = _context()
    response = _response(document_id, chunk_id)
    if mutation == "option_count":
        response["questions"][0]["options"].pop()
        expected_stage = "schema_validation"
    elif mutation == "missing_source_id":
        del response["questions"][0]["sources"][0]["chunk_id"]
        expected_stage = "schema_validation"
    else:
        response["questions"][0]["sources"][0]["chunk_id"] = str(uuid4())
        expected_stage = "source_reference"

    with pytest.raises(ValueError):
        _validate(json.dumps(response), chunks, actual)

    assert events[0][1]["stage"] == expected_stage
    assert str(document_id) not in repr(events)
    assert str(chunk_id) not in repr(events)
