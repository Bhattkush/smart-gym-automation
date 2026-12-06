from alembic import context

from app.db import engine
from app.models import Base


def include_name(name, object_type, _parent_names):
    return object_type != "table" or name != "apscheduler_jobs"


if context.is_offline_mode():
    context.configure(url=engine.url, target_metadata=Base.metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()
else:
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=Base.metadata, include_name=include_name)
        with context.begin_transaction():
            context.run_migrations()
