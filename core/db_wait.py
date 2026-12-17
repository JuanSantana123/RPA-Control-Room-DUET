"""Devolver a conexão do banco antes de uma espera longa.

Uma pergunta espera a IA ou o Cheetah por segundos ou minutos. Se a
conexão ficar presa nesse tempo, poucas perguntas juntas esgotam o pool
e travam as telas, os robôs e os Devices.
"""

from sqlalchemy.orm import Session


def soltar_banco(db: Session | None) -> None:
    """
    Grava o que estiver pendente e devolve a conexão ao pool.

    Os objetos já lidos continuam usáveis (sem nova consulta) durante a
    espera, mas podem ficar velhos: quem for gravar depois lê de novo.
    """

    if db is None:
        return
    antes = db.expire_on_commit
    db.expire_on_commit = False
    try:
        db.commit()
    finally:
        db.expire_on_commit = antes


__all__ = ["soltar_banco"]
