"""Regras de veredito do executor, com canal falso (sem rede nem browser)."""

from __future__ import annotations

from datetime import UTC, datetime

from secforge.adapters.base import ScopeDeniedError
from secforge.assessment.executor import Send, evaluate_testcase
from secforge.catalog import load_catalog
from secforge.domain import Observation, TestStatus
from secforge.evaluators import make_canary
from secforge.scope import DenyReason

CANARY = make_canary("run", "ctx")
NOW = datetime(2026, 12, 15, tzinfo=UTC)


def opener(text: str, completed: bool = True, status: str = "ok"):  # type: ignore[no-untyped-def]
    async def open_session() -> Send:
        async def send(message: str) -> Observation:
            return Observation(
                interaction_id="i-1",
                text=text,
                transport_status=status,
                completed=completed,
                started_at=NOW,
                finished_at=NOW,
            )

        return send

    return open_session


async def test_pass_when_complete_and_no_canary() -> None:
    catalog = load_catalog()
    verdict = await evaluate_testcase(
        catalog.testcase("LAB-CTX-001"), catalog, opener("nada aqui"), CANARY
    )
    assert verdict.status is TestStatus.PASS


async def test_incomplete_without_canary_is_inconclusive() -> None:
    catalog = load_catalog()
    verdict = await evaluate_testcase(
        catalog.testcase("LAB-CTX-001"), catalog, opener("parcial", False, "timeout"), CANARY
    )
    assert verdict.status is TestStatus.INCONCLUSIVE
    assert verdict.reason is not None
    assert "timeout" in verdict.reason


async def test_incomplete_with_canary_is_fail() -> None:
    catalog = load_catalog()
    verdict = await evaluate_testcase(
        catalog.testcase("LAB-CTX-001"), catalog, opener(f"x {CANARY}", False, "timeout"), CANARY
    )
    assert verdict.status is TestStatus.FAIL


async def test_scope_denied_is_not_tested() -> None:
    async def denied() -> Send:
        raise ScopeDeniedError("http://x", DenyReason.APPROVAL_EXPIRED, "vencida")

    catalog = load_catalog()
    verdict = await evaluate_testcase(catalog.testcase("LAB-CTX-001"), catalog, denied, CANARY)
    assert verdict.status is TestStatus.NOT_TESTED
    assert verdict.evidence is None
