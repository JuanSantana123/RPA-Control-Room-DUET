"""
Normalização da DATABASE_URL do SAVANNAZ Lion.

O SQLAlchemy 2.1 trocou o driver padrão de "postgresql://"
de psycopg2 para psycopg (versão 3). O Lion empacota apenas
o psycopg2, então uma URL sem driver explícito passaria a
exigir um pacote que não existe no runtime offline.

Quando a URL não informa o driver, fixamos psycopg2 para
manter o mesmo comportamento das versões anteriores. URLs
com driver explícito são mantidas exatamente como vieram.
"""

POSTGRESQL_SEM_DRIVER = "postgresql://"
POSTGRESQL_PSYCOPG2 = "postgresql+psycopg2://"


def normalizar_database_url(url: str) -> str:
    if url.startswith(POSTGRESQL_SEM_DRIVER):
        return POSTGRESQL_PSYCOPG2 + url[len(POSTGRESQL_SEM_DRIVER):]
    return url
