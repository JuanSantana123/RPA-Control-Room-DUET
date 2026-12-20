"""Credenciais de automação e os nomes dos campos, para uma tela escolher.

Nunca devolve um valor.
"""

from sqlalchemy.orm import Session

from models import VaultCredential, VaultField


def credential_options(db: Session) -> list[dict]:
    fields: dict[int, list[str]] = {}
    for credential_id, name in db.query(VaultField.credential_id, VaultField.name).order_by(VaultField.id).all():
        names = fields.setdefault(credential_id, [])
        if name not in names:
            names.append(name)
    return [
        {"id": i, "name": n, "fields": fields.get(i, [])}
        for i, n in db.query(VaultCredential.id, VaultCredential.name)
        .filter(VaultCredential.scope == "automation")
        .order_by(VaultCredential.name)
        .all()
    ]
