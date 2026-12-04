from app.api.validation_errors import sanitize_validation_errors


def test_sensitive_input_is_removed_without_mutating_source():
    errors = [
        {
            "type": "too_short",
            "loc": ("body", "password"),
            "msg": "String should have at least 8 characters",
            "input": "123",
            "ctx": {"error": "value 123", "min_length": 8},
        }
    ]

    cleaned = sanitize_validation_errors(errors)

    assert cleaned[0]["input"] is None
    assert cleaned[0]["ctx"] == {"error": "[REDACTED]", "min_length": 8}
    assert cleaned[0]["loc"] == ("body", "password")
    assert errors[0]["input"] == "123"


def test_other_locations_and_secrets_are_sanitized():
    errors = [
        {"type": "string_type", "loc": ("body", "LoginRequest", "password"), "input": 12345},
        {"type": "string_type", "loc": ("header", "Authorization"), "input": "Bearer secret"},
    ]

    cleaned = sanitize_validation_errors(errors)

    assert all(error["input"] is None for error in cleaned)


def test_non_sensitive_input_is_preserved():
    errors = [{"type": "value_error", "loc": ("body", "email"), "input": "bad-email"}]

    cleaned = sanitize_validation_errors(errors)

    assert cleaned[0]["input"] == "bad-email"
