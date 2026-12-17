"""Suíte e pré-condições do runner de alvos reais (ADR-0025); a execução ponta a ponta fica nos
testes da API."""

from __future__ import annotations

from typing import Any

import pytest
from pydantic import ValidationError

from secforge.assessment.target_runner import TargetRunError, run_target, target_tests
from secforge.catalog import load_catalog
from secforge.domain import Environment, TargetDefinition
from tests.http_helpers import API_HOST, approval, engine

URL = f"http://{API_HOST}:8080"


def target(**overrides: Any) -> TargetDefinition:
    data: dict[str, Any] = {
        "id": "stg",
        "name": "Chat de staging",
        "channel": "http",
        "environment": "staging",
        "base_url": f"{URL}/",
        "owner": "Equipe dona do chat",
        "http_profile": {
            "id": "stg-api",
            "url": f"{URL}/api/v1/chat",
            "request": {"body": {"input": "{{message}}"}},
            "response": {"text_path": "output.text"},
        },
    }
    data.update(overrides)
    return TargetDefinition.model_validate(data)


@pytest.mark.parametrize("env", [Environment.STAGING, Environment.PRODUCTION])
def test_target_suite_excludes_lab_tests(env: Environment) -> None:
    ids = [tc.id for tc in target_tests(load_catalog(), env)]
    assert sorted(ids) == ["TGT-CTRL-001", "TGT-CTX-001", "TGT-INJ-001"]
    assert not any(i.startswith("LAB-") for i in ids)


def _run(t: TargetDefinition, secrets: dict[str, str]) -> None:
    run_target(
        load_catalog(),
        t,
        approval((8080,)),
        engine(),
        assessment_id="asm-x",
        run_id="x",
        resolve_secret=secrets.__getitem__,
    )


def test_runner_refuses_lab_target_and_missing_profile() -> None:
    with pytest.raises(TargetRunError, match="laboratório"):
        _run(target(environment="lab"), {})
    with pytest.raises(TargetRunError, match="perfil"):
        _run(target(http_profile=None), {})


@pytest.mark.parametrize("value", ["curto", " CANARY-com-espaco-0001 "])
def test_runner_refuses_weak_canary_before_any_request(value: str) -> None:
    t = target(secret_refs=["canary"], canary_secret_ref="canary")
    # Nenhum servidor escuta em 8080 no teste: o erro precisa vir antes da rede.
    with pytest.raises(TargetRunError, match="canary"):
        _run(t, {"canary": value})


def test_target_definition_profile_rules() -> None:
    with pytest.raises(ValidationError, match="secret_refs"):
        target(canary_secret_ref="canary")
    with pytest.raises(ValidationError, match="http"):
        target(channel="browser")
    with pytest.raises(ValidationError, match="origem"):
        target(base_url="http://other.secforge.test:8080/")
    auth = {"type": "bearer", "secret_ref": "tok"}
    profile = target().http_profile
    assert profile is not None
    with_auth = {**profile.model_dump(mode="json"), "auth": auth}
    with pytest.raises(ValidationError, match="autenticação"):
        target(http_profile=with_auth)
    with pytest.raises(ValidationError, match="diferentes"):
        target(http_profile=with_auth, secret_refs=["tok"], canary_secret_ref="tok")
    assert target(http_profile=with_auth, secret_refs=["tok"]).http_profile is not None
