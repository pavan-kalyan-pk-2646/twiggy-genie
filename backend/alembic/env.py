from logging.config import fileConfig

from alembic import context

from app import models  # noqa: F401  (registers every table)
from app.config import get_settings
from app.db import Base, get_engine

if context.config.config_file_name:
    fileConfig(context.config.config_file_name, disable_existing_loggers=False)
target = Base.metadata

if context.is_offline_mode():
    context.configure(url=get_settings().database_url, target_metadata=target, literal_binds=True, compare_type=True)
    with context.begin_transaction():
        context.run_migrations()
else:
    with get_engine().connect() as conn:
        context.configure(connection=conn, target_metadata=target, compare_type=True)
        with context.begin_transaction():
            context.run_migrations()
