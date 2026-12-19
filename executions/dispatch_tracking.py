"""Execuções cujo despacho ainda está em andamento neste processo.

Durante o envio do pacote a Execution já está "running", mas o Cheetah
ainda não a conhece. Sem este registro, a reconciliação confundiria um
envio demorado com uma execução perdida.

O registro vive em memória de propósito: se o Lion reiniciar, o
despacho morreu com ele e a execução pode ser reconciliada.
"""

import threading
from contextlib import contextmanager


_em_andamento: set[int] = set()
_lock = threading.Lock()


@contextmanager
def acompanhar_despacho():
    """Entrega uma função que marca a Execution até o fim do bloco."""
    marcadas: set[int] = set()

    def marcar(execution_id: int | None) -> None:
        if execution_id is None:
            return
        marcadas.add(execution_id)
        with _lock:
            _em_andamento.add(execution_id)

    try:
        yield marcar
    finally:
        with _lock:
            _em_andamento.difference_update(marcadas)


def despacho_em_andamento(execution_id: int) -> bool:
    with _lock:
        return execution_id in _em_andamento
