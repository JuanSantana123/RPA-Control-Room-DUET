from installer_tooling.windows.common.redaction import REDACTED, redact_mapping, redact_text


def test_nested_secrets_are_redacted_without_mutating_safe_values():
    source = {"database": {"password": "segredo", "host": "db.local"}, "items": [{"agent_token": "abc"}]}
    result = redact_mapping(source)
    assert result == {"database": {"password": REDACTED, "host": "db.local"}, "items": [{"agent_token": REDACTED}]}
    assert source["database"]["password"] == "segredo"


def test_text_redaction_handles_multiple_secret_values():
    assert redact_text("senha=abc token=xyz", ["abc", "xyz"]) == f"senha={REDACTED} token={REDACTED}"
