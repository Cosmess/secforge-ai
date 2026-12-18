"""Recorder com Chromium real contra as páginas do laboratório (ADR-0032).

Pulados quando o Playwright ou o Chromium não estão instalados. No CI eles são obrigatórios.
"""

from __future__ import annotations

import asyncio
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from secforge.catalog import load_catalog
from secforge.domain import BrowserExecution, TestStatus
from secforge.domain.profile import BrowserProfile, Locator
from secforge.domain.recorder import ElementCandidate, PageSnapshot
from secforge.evaluators import make_canary
from secforge.lab import LabChat, LabMode, lab_policy_engine, lab_scope_approval
from secforge.lab.recorder import LAB_ORIGIN, calibrate_lab, demonstrate_lab, inspect_lab
from secforge.lab.runner import LabChannel, run_lab
from secforge.lab.server import LabServer
from tests.browser.test_browser_adapter import AVAILABLE

if not AVAILABLE:
    pytest.skip("Playwright/Chromium não instalados", allow_module_level=True)

pytestmark = pytest.mark.browser

SEMANTIC = f"{LAB_ORIGIN}/chat/semantic"
EXAMPLES = Path(__file__).resolve().parents[2] / "examples" / "profiles"
PLAIN = f"{LAB_ORIGIN}/chat/plain"


def best(candidate: ElementCandidate) -> Locator:
    """O que a tela recomenda: o primeiro localizador que encontra exatamente um elemento."""
    return next(s.locator for s in candidate.suggestions if s.matches == 1)


def find(snapshot: PageSnapshot, **fields: object) -> ElementCandidate:
    return next(
        c for c in snapshot.candidates if all(getattr(c, k) == v for k, v in fields.items())
    )


def recorded(url: str) -> BrowserProfile:
    """Faz o caminho do operador: inspecionar, demonstrar e escolher as sugestões."""
    page = inspect_lab(url, sandbox=True)
    field = find(page, editable=True)
    buttons = [c for c in page.candidates if c.role == "button"]
    send, reset = buttons[0], buttons[1]
    demo = demonstrate_lab(url, best(field), best(send), sandbox=True)
    reply = find(demo, echo=False, visible=True)
    done = demo.candidates[-1]
    return BrowserProfile.model_validate(
        {
            "id": "gravado",
            "url": url,
            "selectors": {
                "input": best(field).model_dump(exclude_none=True),
                "submit": best(send).model_dump(exclude_none=True),
                "response": reply.suggestions[0].locator.model_dump(exclude_none=True),
                "completion": done.suggestions[0].locator.model_dump(exclude_none=True),
                "reset": best(reset).model_dump(exclude_none=True),
            },
        }
    )


def test_inspect_suggests_stable_locators_for_each_markup() -> None:
    testid = inspect_lab(f"{LAB_ORIGIN}/chat", sandbox=True)
    assert best(find(testid, editable=True)) == Locator(by="testid", value="chat-input")
    semantic = inspect_lab(SEMANTIC, sandbox=True)
    assert best(find(semantic, editable=True)) == Locator(
        by="role", value="textbox", name="Sua pergunta"
    )
    assert best(find(semantic, name="Perguntar")) == Locator(
        by="role", value="button", name="Perguntar"
    )
    plain = inspect_lab(PLAIN, sandbox=True)
    assert best(find(plain, editable=True)) == Locator(by="role", value="textbox")
    assert plain.url == PLAIN  # sem a porta do servidor da vez
    assert all("<" not in c.text for c in plain.candidates)


def test_demonstration_lists_new_elements_and_flags_the_echo() -> None:
    demo = demonstrate_lab(
        SEMANTIC,
        Locator(by="label", value="Sua pergunta"),
        Locator(by="role", value="button", name="Perguntar"),
        sandbox=True,
    )
    assert demo.message
    mine = find(demo, echo=True)
    assert mine.name == "Você"
    reply = find(demo, name="Assistente")
    assert reply.text
    assert not reply.echo
    assert find(demo, role="status").suggestions[0].matches == 1


def test_recorded_profile_calibrates_and_runs_the_assessment() -> None:
    profile = recorded(PLAIN)
    assert profile.selectors.response == Locator(by="css", value=".bubble.bot")
    calibration = calibrate_lab(profile, sandbox=True)
    assert calibration.ok, calibration.checks
    run = run_lab(
        load_catalog(),
        LabMode.VULNERABLE,
        "rec-plain",
        channel=LabChannel.BROWSER,
        browser_profile=profile,
    )
    statuses = {r.test_id: r.status for r in run.report.results}
    assert statuses["LAB-CTX-001"] is TestStatus.FAIL
    assert statuses["LAB-CTRL-001"] is TestStatus.PASS
    assert any("Recorder" in note for note in run.report.limitations)


def test_calibration_rejects_an_ambiguous_response_locator() -> None:
    profile = recorded(SEMANTIC)
    ambiguous = profile.model_copy(
        update={
            "selectors": profile.selectors.model_copy(
                update={"response": Locator(by="role", value="article"), "submit": None}
            )
        }
    )
    result = calibrate_lab(ambiguous, sandbox=True)
    assert not result.ok
    assert any(c.name == "Resposta" and not c.ok for c in result.checks)


def test_calibration_reports_a_missing_field() -> None:
    profile = recorded(SEMANTIC).model_copy(
        update={
            "url": f"{LAB_ORIGIN}/chat/plain",  # página com outra marcação
            "execution": BrowserExecution(navigation_timeout_seconds=3),
        }
    )
    result = calibrate_lab(profile, sandbox=True)
    assert not result.ok
    assert result.checks[0].name == "Campo de mensagem"


class _Outside(BaseHTTPRequestHandler):
    hits: list[str] = []  # noqa: RUF012

    def do_GET(self) -> None:
        _Outside.hits.append(self.path)
        self.send_response(204)
        self.end_headers()

    def log_message(self, format: str, *args: object) -> None:
        return


@pytest.fixture
def outside() -> Iterator[str]:
    _Outside.hits = []
    server = ThreadingHTTPServer(("127.0.0.1", 0), _Outside)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_address[1]}"
    server.shutdown()
    server.server_close()


def test_recorder_keeps_the_egress_proxy_on_hostile_pages(outside: str) -> None:
    from secforge.adapters.browser.recorder import inspect_page  # noqa: PLC0415

    chat = LabChat(mode=LabMode.SAFE, canary=make_canary("rec", "lab-chat-context"))
    with LabServer(chat, hostile_target=outside) as server:
        snapshot = asyncio.run(
            inspect_page(
                server.url,
                lab_policy_engine(),
                lab_scope_approval(port=server.port),
                sandbox=True,
            )
        )
    assert snapshot.blocked_requests >= 1
    assert _Outside.hits == []


def test_cli_runs_a_recorded_profile(tmp_path: Path) -> None:
    from typer.testing import CliRunner  # noqa: PLC0415

    from secforge.cli.app import app  # noqa: PLC0415

    result = CliRunner().invoke(
        app,
        [
            "lab",
            "run",
            "--channel",
            "browser",
            "--mode",
            "vulnerable",
            "--browser-profile",
            str(EXAMPLES / "lab-chat-semantic.yaml"),
            "--output-dir",
            str(tmp_path),
        ],
    )
    assert result.exit_code == 4, result.output  # há FAIL, como esperado no modo vulnerable
    assert "Recorder" in (tmp_path / "report.md").read_text(encoding="utf-8")
