import pytest

from core.legacy_compat import LEGACY_ENV_PREFIX
from variables.rules import (
    DECLARATION_FILE,
    VariableRuleError,
    normalize_name,
    read_declaration,
    validate_comment,
    validate_name,
    validate_value,
)


def test_aceita_nomes_validos():
    for nome in ("financeiro_email", "A", "x" * 64, "Pasta_2"):
        assert validate_name(nome) == nome


def test_remove_espacos_nas_pontas_do_nome():
    assert validate_name("  financeiro_email ") == "financeiro_email"


def test_recusa_nomes_invalidos():
    for nome in (
        "",
        "1abc",
        "com espaço",
        "ação",
        "x" * 65,
        "rpa_token",
        "Savannaz_X",
        LEGACY_ENV_PREFIX + "A",
        "path",
        "TEMP",
        "PythonPath",
        "a-b",
    ):
        with pytest.raises(VariableRuleError):
            validate_name(nome)


@pytest.mark.parametrize(
    "nome",
    [
        "PYTHONUTF8",
        "python_io_encoding",
        "USERNAME",
        "userdomain",
        "COMPUTERNAME",
        "SystemDrive",
        "SSL_CERT_FILE",
        "SSL_CERT_DIR",
        "REQUESTS_CA_BUNDLE",
        "CURL_CA_BUNDLE",
    ],
)
def test_recusa_variaveis_que_mudam_python_identidade_ou_certificados(nome):
    with pytest.raises(VariableRuleError):
        validate_name(nome)


def test_recusa_nome_que_nao_e_texto():
    with pytest.raises(VariableRuleError):
        validate_name(None)  # type: ignore[arg-type]


def test_normaliza_sem_diferenciar_maiusculas():
    assert normalize_name("Financeiro_Email") == "financeiro_email"


def test_valor_e_comentario():
    assert validate_value("financeiro@empresa.com") == "financeiro@empresa.com"
    assert validate_value("x" * 4000) == "x" * 4000
    for invalido in ("", "a\nb", "a\rb", "a\x00", "x" * 4001):
        with pytest.raises(VariableRuleError):
            validate_value(invalido)
    assert validate_comment(None) == ""
    assert validate_comment("Email do time financeiro") == "Email do time financeiro"
    assert validate_comment("x" * 500) == "x" * 500
    with pytest.raises(VariableRuleError):
        validate_comment("x" * 501)


def test_declaracao_ausente_e_valida():
    assert DECLARATION_FILE == "savannaz-variables.json"
    assert read_declaration({"main.py": b""}) == []
    body = b'{"schema_version": 1, "variables": ["financeiro_email", "pasta"]}'
    assert read_declaration({"savannaz-variables.json": body}) == ["financeiro_email", "pasta"]


def test_declaracao_aceita_bom_utf8():
    body = '\ufeff{"schema_version": 1, "variables": ["a"]}'.encode("utf-8")
    assert read_declaration({"savannaz-variables.json": body}) == ["a"]


def test_declaracao_invalida():
    for body in (
        b"{",
        b"[]",
        b'{"schema_version": 2, "variables": []}',
        b'{"schema_version": 1, "variables": "x"}',
        b'{"schema_version": 1, "variables": [1]}',
        b'{"schema_version": 1, "variables": ["a", "A"]}',
        b'{"schema_version": 1, "variables": ["RPA_X"]}',
        b"\xff\xfe",
    ):
        with pytest.raises(VariableRuleError):
            read_declaration({"savannaz-variables.json": body})
