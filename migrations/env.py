from logging.config import fileConfig
import os

from alembic import context
from sqlalchemy import engine_from_config, pool

from core.database_url import normalizar_database_url
from database import Base
import models  # noqa: F401 - registra todos os modelos no metadata


config = context.config

if config.config_file_name is not None:
    # O Alembic pode reconfigurar o logging durante migrations,
    # porém não deve desabilitar os loggers já criados pelo SAVANNAZ.
    #
    # Sem disable_existing_loggers=False, o logger
    # "control_room" é marcado como disabled=True durante
    # o bootstrap do banco.
    fileConfig(
        config.config_file_name,
        disable_existing_loggers=False,
    )

database_url = os.getenv("DATABASE_URL")
if not database_url:
    raise RuntimeError("DATABASE_URL não configurada para executar migrações.")
database_url = normalizar_database_url(database_url)

config.set_main_option("sqlalchemy.url", database_url.replace("%", "%%"))
target_metadata = Base.metadata


def run_migrations_offline():
    context.configure(
        url=database_url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
        compare_server_default=True,
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online():
    supplied_connection = config.attributes.get("connection")

    def run_with_connection(connection):
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
            compare_server_default=True,
        )

        with context.begin_transaction():
            context.run_migrations()

    if supplied_connection is not None:
        run_with_connection(supplied_connection)
        return

    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        run_with_connection(connection)


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
