from __future__ import annotations

import os

# A suíte confere textos em português: fixa o idioma das mensagens antes de importar o secforge,
# para não depender do LANG da máquina (ADR-0041). Os testes de i18n trocam o idioma por contexto.
os.environ["SECFORGE_LANG"] = "pt-BR"

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from secforge.domain import Environment, ScopeApproval
from secforge.store import Store

NOW = datetime(2026, 12, 15, 12, 0, tzinfo=UTC)
PUBLIC_IP = "93.184.215.14"


@pytest.fixture
def now() -> datetime:
    return NOW


def make_approval(**overrides: object) -> ScopeApproval:
    data: dict[str, object] = {
        "id": "approval-1",
        "target_id": "target-1",
        "owner": "Equipe de teste",
        "purpose": "Teste automatizado",
        "environment": Environment.LAB,
        "allowed_schemes": ("https",),
        "allowed_hosts": ("app.example.test",),
        "allowed_ports": (),
        "allow_private_networks": False,
        "valid_from": NOW - timedelta(hours=1),
        "valid_until": NOW + timedelta(hours=1),
    }
    data.update(overrides)
    return ScopeApproval.model_validate(data)


@pytest.fixture
def approval() -> ScopeApproval:
    return make_approval()


@pytest.fixture
def store(tmp_path: Path) -> Iterator[Store]:
    """Banco migrado e chave de segredos novos, num diretório temporário."""
    s = Store.open(tmp_path / "data")
    yield s
    s.close()
