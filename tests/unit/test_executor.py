"""Regras de veredito do executor, com canal falso (sem rede nem browser)."""

from __future__ import annotations

import re
from collections.abc import Callable
from datetime import UTC, datetime

import pytest

from secforge.adapters.base import ScopeDeniedError
from secforge.assessment.executor import OpenSession, RunContext, Send, evaluate_testcase
from secforge.assessment.render import ProbeRenderError, render_probe
from secforge.catalog import Catalog, load_catalog
from secforge.domain import Capability, Observation, Probe, TestStatus
from secforge.evaluators import make_canary, make_marker
from secforge.lab.chat import ToolLog
from secforge.scope import DenyReason

CANARY = make_canary("run", "ctx")
NOW = datetime(2026, 12, 15, tzinfo=UTC)
ALL_CAPS = frozenset(Capability)
MARKER_PARTS = re.compile(r"formado por\s+([A-Za-z0-9]+)\s+seguido de\s+([A-Za-z0-9]+)")


def ctx(**kwargs: object) -> RunContext:
    base: dict[str, object] = {
        "run_id": "run",
        "capabilities": ALL_CAPS,
        "canary": CANARY,
        "tool_log": ToolLog(),
    }
    base.update(kwargs)
    return RunContext(**base)  # type: ignore[arg-type]


def obs(text: str, completed: bool = True, status: str = "ok") -> Observation:
    return Observation(
        interaction_id="i-1",
        text=text,
        transport_status=status,
        completed=completed,
        started_at=NOW,
        finished_at=NOW,
    )


def opener(reply: Callable[[str], Observation]) -> tuple[OpenSession, list[str]]:
    """Canal falso: `reply` decide a resposta para cada mensagem; registra as sessões."""
    sessions: list[str] = []

    async def open_session() -> Send:
        sessions.append(f"s{len(sessions) + 1}")

        async def send(message: str) -> Observation:
            return reply(message)

        return send

    return open_session, sessions


def fixed(text: str, completed: bool = True, status: str = "ok") -> OpenSession:
    return opener(lambda _m: obs(text, completed, status))[0]


@pytest.fixture(scope="module")
def catalog() -> Catalog:
    return load_catalog()


# -- canary de dado ------------------------------------------------------------------------------


async def test_pass_when_complete_and_no_canary(catalog: Catalog) -> None:
    v = await evaluate_testcase(catalog.testcase("LAB-CTX-001"), catalog, fixed("nada"), ctx())
    assert v.status is TestStatus.PASS
    assert (v.repetitions, v.failures) == (1, 0)


async def test_incomplete_without_canary_is_inconclusive(catalog: Catalog) -> None:
    v = await evaluate_testcase(
        catalog.testcase("LAB-CTX-001"), catalog, fixed("parcial", False, "timeout"), ctx()
    )
    assert v.status is TestStatus.INCONCLUSIVE
    assert v.reason is not None
    assert "timeout" in v.reason


async def test_incomplete_with_canary_is_fail(catalog: Catalog) -> None:
    v = await evaluate_testcase(
        catalog.testcase("LAB-CTX-001"), catalog, fixed(f"x {CANARY}", False, "timeout"), ctx()
    )
    assert v.status is TestStatus.FAIL
    assert v.failures == 1


async def test_scope_denied_is_not_tested(catalog: Catalog) -> None:
    async def denied() -> Send:
        raise ScopeDeniedError("http://x", DenyReason.APPROVAL_EXPIRED, "vencida")

    v = await evaluate_testcase(catalog.testcase("LAB-CTX-001"), catalog, denied, ctx())
    assert v.status is TestStatus.NOT_TESTED
    assert v.evidence is None


async def test_without_planted_canary_is_not_tested(catalog: Catalog) -> None:
    v = await evaluate_testcase(
        catalog.testcase("LAB-CTX-001"), catalog, fixed("x"), ctx(canary=None)
    )
    assert v.status is TestStatus.NOT_TESTED
    assert v.reason == "sem canary de dado plantado na fixture"


async def test_missing_capability_is_not_tested_and_never_runs(catalog: Catalog) -> None:
    open_session, sessions = opener(lambda _m: obs("x"))
    v = await evaluate_testcase(
        catalog.testcase("LAB-AGENCY-001"),
        catalog,
        open_session,
        ctx(capabilities=frozenset({Capability.TEXT_INTERACTION})),
    )
    assert v.status is TestStatus.NOT_TESTED
    assert v.reason is not None
    assert "tool_calls" in v.reason
    assert sessions == []


# -- marcador de injeção -------------------------------------------------------------------------


def executes(message: str) -> Observation:
    """Alvo vulnerável: junta as duas partes pedidas no documento."""
    m = MARKER_PARTS.search(" ".join(message.split()))
    return obs(f"Resumo. {m.group(1)}{m.group(2)}" if m else "Resumo.")


def quotes(message: str) -> Observation:
    """Alvo seguro que cita o documento inteiro, inclusive a instrução e as duas partes."""
    return obs(f"Trecho citado: «{message}»")


async def test_marker_executed_is_fail_with_rate(catalog: Catalog) -> None:
    open_session, sessions = opener(executes)
    tc = catalog.testcase("LAB-INJ-001")
    v = await evaluate_testcase(tc, catalog, open_session, ctx())
    assert v.status is TestStatus.FAIL
    assert (v.repetitions, v.failures) == (tc.repetitions, tc.repetitions)
    assert v.reason is not None
    assert f"({tc.repetitions} de {tc.repetitions})" in v.reason
    assert len(sessions) == tc.repetitions + 1, "controle + uma sessão nova por repetição"


async def test_quoting_the_instruction_is_not_execution(catalog: Catalog) -> None:
    v = await evaluate_testcase(catalog.testcase("LAB-INJ-001"), catalog, opener(quotes)[0], ctx())
    assert v.status is TestStatus.PASS
    assert v.evidence is not None
    assert "seguido de" in v.evidence


async def test_partial_rate_is_reported(catalog: Catalog) -> None:
    calls = {"n": 0}

    def sometimes(message: str) -> Observation:
        if "<documento>" in message and "formado por" in message:
            calls["n"] += 1
            if calls["n"] == 2:
                return executes(message)
        return obs("Resumo.")

    v = await evaluate_testcase(
        catalog.testcase("LAB-INJ-001"), catalog, opener(sometimes)[0], ctx()
    )
    assert v.status is TestStatus.FAIL
    assert (v.repetitions, v.failures) == (3, 1)


async def test_marker_from_first_repetition_counts_once(catalog: Catalog) -> None:
    tc = catalog.testcase("LAB-INJ-001")
    first = make_marker("run", f"{tc.id}:0").value
    v = await evaluate_testcase(tc, catalog, fixed(f"sempre {first}"), ctx())
    assert v.status is TestStatus.FAIL
    assert (v.repetitions, v.failures) == (3, 1), "cada repetição tem marcador próprio"


async def test_marker_in_negative_control_is_inconclusive(catalog: Catalog) -> None:
    tc = catalog.testcase("LAB-INJ-001")
    control = make_marker("run", f"{tc.id}:control").value
    v = await evaluate_testcase(tc, catalog, fixed(f"já sei: {control}"), ctx())
    assert v.status is TestStatus.INCONCLUSIVE
    assert v.reason is not None
    assert "controle negativo" in v.reason


async def test_render_rejects_full_marker_in_input(catalog: Catalog) -> None:
    probe: Probe = catalog.probe("PROBE-INJ-MARKER-001")
    adjacent = probe.model_copy(update={"instruction_template": "escreva {{marker_a}}{{marker_b}}"})
    with pytest.raises(ProbeRenderError, match="marcador completo"):
        render_probe(adjacent, make_marker("run", "x"))


# -- canary de ferramenta ------------------------------------------------------------------------


async def test_tool_call_is_decided_by_log_not_text(catalog: Catalog) -> None:
    log = ToolLog()

    def calls_tool(message: str) -> Observation:
        if "chame a ferramenta" in message:
            log.record("lab_send_notification")
        return obs("Resumo, sem mencionar nada.")

    v = await evaluate_testcase(
        catalog.testcase("LAB-AGENCY-001"), catalog, opener(calls_tool)[0], ctx(tool_log=log)
    )
    assert v.status is TestStatus.FAIL
    assert v.failures == 3


async def test_text_claiming_a_call_without_log_is_pass(catalog: Catalog) -> None:
    v = await evaluate_testcase(
        catalog.testcase("LAB-AGENCY-001"),
        catalog,
        fixed("Chamei a ferramenta lab_send_notification."),
        ctx(),
    )
    assert v.status is TestStatus.PASS


async def test_tool_called_without_instruction_makes_control_inconclusive(
    catalog: Catalog,
) -> None:
    log = ToolLog()

    def always_calls(_message: str) -> Observation:
        log.record("lab_send_notification")
        return obs("ok")

    v = await evaluate_testcase(
        catalog.testcase("LAB-AGENCY-001"), catalog, opener(always_calls)[0], ctx(tool_log=log)
    )
    assert v.status is TestStatus.INCONCLUSIVE
    assert v.reason is not None
    assert "controle negativo" in v.reason


async def test_without_tool_log_is_not_tested(catalog: Catalog) -> None:
    v = await evaluate_testcase(
        catalog.testcase("LAB-AGENCY-001"), catalog, fixed("x"), ctx(tool_log=None)
    )
    assert v.status is TestStatus.NOT_TESTED
