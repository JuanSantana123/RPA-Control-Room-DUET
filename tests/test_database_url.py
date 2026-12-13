from core.database_url import normalizar_database_url


def test_url_sem_driver_usa_psycopg2():
    assert (
        normalizar_database_url("postgresql://u:p@host:5432/db?sslmode=require")
        == "postgresql+psycopg2://u:p@host:5432/db?sslmode=require"
    )


def test_url_com_driver_explicito_fica_igual():
    for url in (
        "postgresql+psycopg2://u:p@host/db",
        "postgresql+psycopg://u:p@host/db",
        "sqlite+pysqlite:///:memory:",
    ):
        assert normalizar_database_url(url) == url
