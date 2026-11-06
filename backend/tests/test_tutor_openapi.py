from app.main import app


def test_send_message_openapi_documents_runtime_success_schemas_and_retry_after():
    operation = app.openapi()["paths"][
        "/api/v1/tutor/conversations/{conversation_id}/messages"
    ]["post"]
    responses = operation["responses"]

    for status in ("200", "201"):
        schema = responses[status]["content"]["application/json"]["schema"]
        assert schema["$ref"] == "#/components/schemas/MessageSendResponse"

    pending = responses["202"]
    assert pending["content"]["application/json"]["schema"]["$ref"] == (
        "#/components/schemas/MessagePendingResponse"
    )
    assert pending["headers"]["Retry-After"]["schema"] == {
        "type": "integer",
        "minimum": 1,
    }


def test_send_message_openapi_documents_problem_details_and_retryable_history_field():
    schema = app.openapi()
    responses = schema["paths"][
        "/api/v1/tutor/conversations/{conversation_id}/messages"
    ]["post"]["responses"]

    for status in ("401", "403", "404", "409", "422", "429", "502", "503", "504"):
        media = responses[status]["content"]["application/problem+json"]
        assert media["schema"]["type"] == "object"
        assert {"type", "title", "status", "detail", "code"}.issubset(
            media["schema"]["properties"]
        )

    for status in ("429", "503"):
        assert responses[status]["headers"]["Retry-After"]["schema"] == {
            "type": "integer",
            "minimum": 1,
        }

    message_read = schema["components"]["schemas"]["MessageRead"]
    assert message_read["properties"]["retryable"]["type"] == "boolean"
    assert "retryable" not in responses["503"]["content"]["application/problem+json"]["schema"]["properties"]
