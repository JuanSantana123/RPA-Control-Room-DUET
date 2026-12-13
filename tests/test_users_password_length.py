from unittest.mock import MagicMock

from auth import users_service
from schemas.auth import UserCreate


def test_criar_usuario_rejeita_senha_longa_antes_do_hash(monkeypatch):
    """O bcrypt 5 recusa mais de 72 bytes: a política deve responder antes do hash."""

    db = MagicMock()
    db.query.return_value.filter.return_value.first.return_value = None

    def hash_nao_deve_rodar(_senha):
        raise AssertionError("hash gerado antes da política de senha")

    monkeypatch.setattr(users_service, "gerar_hash_senha", hash_nao_deve_rodar)

    resultado = users_service.criar_usuario_service(
        UserCreate(
            username="operador",
            password="Aa1#" + "x" * 80,
            name="Operador",
        ),
        db,
    )

    assert resultado["status"] == "error"
    assert resultado["message"] == "A senha deve possuir no máximo 72 bytes."
    db.add.assert_not_called()
