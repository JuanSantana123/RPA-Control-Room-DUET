"""Leitura, no código Python do Robot, dos nomes de variáveis usados.

O Lion não pede mais um arquivo de declaração: os nomes lidos com
``os.getenv("x")``, ``os.environ["x"]`` e ``os.environ.get("x")`` são
a lista do Robot. Cada nome precisa existir em Variáveis.
"""

import pytest

from variables.code_scan import scan_variable_reads
from variables.rules import VariableRuleError


def test_le_os_tres_jeitos_de_ler_variavel():
    codigo = (
        "import os\n"
        'a = os.getenv("financeiro_email")\n'
        'b = os.environ["pasta_saida"]\n'
        'c = os.environ.get("erp_url", "padrao")\n'
    )
    assert scan_variable_reads({"main.py": codigo.encode()}) == ["financeiro_email", "pasta_saida", "erp_url"]


def test_sem_leitura_nao_tem_variavel():
    assert scan_variable_reads({"main.py": b"print('oi')\n", "README.md": b'os.getenv("x")'}) == []


def test_aceita_import_com_apelido_e_from_os():
    codigo = (
        "import os as sistema\n"
        "from os import getenv, environ as ambiente\n"
        "from os import getenv as pega\n"
        'sistema.getenv("a")\n'
        'getenv("b")\n'
        'ambiente["c"]\n'
        'ambiente.get("d")\n'
        'pega("e")\n'
    )
    assert scan_variable_reads({"main.py": codigo.encode()}) == ["a", "b", "c", "d", "e"]


def test_ignora_escrita_teste_de_presenca_e_nome_calculado():
    codigo = (
        "import os\n"
        'os.environ["saida"] = "x"\n'
        'del os.environ["apagar"]\n'
        'print("outra" in os.environ)\n'
        "nome = 'y'\n"
        "os.getenv(nome)\n"
        'os.environ.setdefault("padrao", "1")\n'
    )
    assert scan_variable_reads({"main.py": codigo.encode()}) == []


def test_ignora_getenv_que_nao_e_do_os():
    codigo = (
        "import config\n"
        'config.getenv("x")\n'
        'config.environ["y"]\n'
        "def getenv(nome):\n    return nome\n"
    )
    assert scan_variable_reads({"main.py": codigo.encode()}) == []


def test_junta_arquivos_sem_repetir_e_sem_diferenciar_maiusculas():
    nomes = scan_variable_reads(
        {
            "robo/etapas.py": b'import os\nos.environ["Financeiro_Email"]\nos.getenv("erp")\n',
            "main.py": b'import os\nos.getenv("financeiro_email")\nos.getenv("pasta")\n',
        }
    )
    assert nomes == ["financeiro_email", "pasta", "erp"]


def test_ignora_pastas_de_ambiente_e_bibliotecas_instaladas():
    leitura = b'import os\nos.getenv("HOME")\n'
    contents = {
        "main.py": b"print(1)\n",
        "venv/Lib/site-packages/pacote/x.py": leitura,
        ".venv/lib/a.py": leitura,
        "libs/site-packages/b.py": leitura,
        "__pycache__/c.py": leitura,
        ".git/hooks/d.py": leitura,
        "Venv/e.py": leitura,
    }
    assert scan_variable_reads(contents) == []


def test_aceita_bom_utf8_e_caminho_windows():
    contents = {"robo\\main.py": '﻿import os\nos.getenv("a")\n'.encode("utf-8")}
    assert scan_variable_reads(contents) == ["a"]


def test_codigo_com_erro_de_sintaxe_bloqueia_com_nome_do_arquivo():
    with pytest.raises(VariableRuleError) as erro:
        scan_variable_reads({"robo/main.py": b"import os\nif True print(1)\n"})
    assert "robo/main.py" in str(erro.value)
    assert "linha 2" in str(erro.value)


def test_arquivo_que_nao_e_utf8_bloqueia():
    with pytest.raises(VariableRuleError) as erro:
        scan_variable_reads({"main.py": b"\xff\xfe\x00x"})
    assert "main.py" in str(erro.value)


def test_arquivo_python_grande_demais_bloqueia():
    from variables.code_scan import MAX_SCAN_FILE_BYTES

    with pytest.raises(VariableRuleError):
        scan_variable_reads({"main.py": b"#" * (MAX_SCAN_FILE_BYTES + 1)})
