"""Ambiente Alembic da plataforma. Executado apenas por `secforge.store.migrate`.

A conexão chega por `config.attributes["connection"]`; não há URL em arquivo .ini.
"""

from alembic import context

from secforge.store.models import Base

connection = context.config.attributes["connection"]
context.configure(
    connection=connection,
    target_metadata=Base.metadata,
    render_as_batch=True,  # SQLite não altera tabelas no lugar; batch recria com cópia
    compare_type=True,
)
with context.begin_transaction():
    context.run_migrations()
