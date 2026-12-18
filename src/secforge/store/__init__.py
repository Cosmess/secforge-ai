"""Persistência da plataforma local: SQLite (WAL), SQLAlchemy 2 e Alembic (ADR-0004, ADR-0020).

Exige o extra `server`. A CLI básica não importa este pacote na inicialização.
"""

from secforge.store.records import (
    Assessment,
    AuditEvent,
    BrowserProfileVersion,
    BrowserSessionInfo,
    FindingTransition,
    Project,
    SecretInfo,
)
from secforge.store.repository import (
    ConflictError,
    NotFoundError,
    ScopeError,
    Store,
    StoreError,
    plan_digest,
)

__all__ = [
    "Assessment",
    "AuditEvent",
    "BrowserProfileVersion",
    "BrowserSessionInfo",
    "ConflictError",
    "FindingTransition",
    "NotFoundError",
    "Project",
    "ScopeError",
    "SecretInfo",
    "Store",
    "StoreError",
    "plan_digest",
]
