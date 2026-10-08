from core.legacy_compat import read_compatible_env


def test_canonical_environment_value_has_priority() -> None:
    result = read_compatible_env(
        "SAVANNAZ_TIMEZONE",
        legacy_names=("DUET_TIMEZONE",),
        environ={
            "SAVANNAZ_TIMEZONE": "America/Recife",
            "DUET_TIMEZONE": "America/Sao_Paulo",
        },
    )

    assert result.value == "America/Recife"
    assert result.source == "canonical"


def test_legacy_environment_value_is_accepted_by_the_single_adapter() -> None:
    result = read_compatible_env(
        "SAVANNAZ_TIMEZONE",
        legacy_names=("DUET_TIMEZONE",),
        environ={"DUET_TIMEZONE": "America/Sao_Paulo"},
    )

    assert result.value == "America/Sao_Paulo"
    assert result.source == "legacy"
    assert result.source_name == "DUET_TIMEZONE"


def test_default_is_returned_when_no_contract_is_configured() -> None:
    result = read_compatible_env(
        "SAVANNAZ_TIMEZONE",
        legacy_names=("DUET_TIMEZONE",),
        default="UTC",
        environ={},
    )

    assert result.value == "UTC"
    assert result.source == "default"


def test_blank_values_do_not_override_a_valid_fallback() -> None:
    result = read_compatible_env(
        "SAVANNAZ_TIMEZONE",
        legacy_names=("DUET_TIMEZONE",),
        default="UTC",
        environ={
            "SAVANNAZ_TIMEZONE": "   ",
            "DUET_TIMEZONE": "America/Fortaleza",
        },
    )

    assert result.value == "America/Fortaleza"
    assert result.source == "legacy"
