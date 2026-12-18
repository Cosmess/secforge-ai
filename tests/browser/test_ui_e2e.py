"""Interface de ponta a ponta no Chromium, contra `secforge-ai serve` real (M3c).

Exige o build da UI (`npm --prefix web run build`). Falha com qualquer erro de console,
inclusive violação de CSP: a interface precisa funcionar sob `script-src 'self'`.
"""

from __future__ import annotations

import os
import re
import socket
import subprocess
import sys
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[2]
UI_DIR = ROOT / "web" / "dist"

if not (UI_DIR / "index.html").is_file():
    if os.environ.get("SECFORGE_REQUIRE_UI"):
        raise RuntimeError("SECFORGE_REQUIRE_UI definido, mas web/dist não foi gerado")
    pytest.skip("build da UI ausente (npm --prefix web run build)", allow_module_level=True)

sync_api = pytest.importorskip("playwright.sync_api")
pytestmark = pytest.mark.browser


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port: int = s.getsockname()[1]
        return port


@pytest.fixture
def server(tmp_path: Path) -> Iterator[tuple[str, str]]:
    port = _free_port()
    stderr = tmp_path / "serve.err"
    with stderr.open("w") as err:
        proc = subprocess.Popen(  # noqa: S603 - argumentos fixos
            [
                sys.executable,
                "-m",
                "secforge.cli.app",
                "serve",
                "--data-dir",
                str(tmp_path / "data"),
                "--port",
                str(port),
                "--ui-dir",
                str(UI_DIR),
            ],
            stdout=subprocess.DEVNULL,
            stderr=err,
        )
    try:
        base = f"http://127.0.0.1:{port}"
        token = ""
        for _ in range(100):
            text = stderr.read_text()
            match = re.search(r"guarde em local seguro\):\n\s+(\S+)", text)
            if match and "Uvicorn running" in text:
                token = match.group(1)
                break
            time.sleep(0.1)
        assert token, stderr.read_text()
        yield base, token
    finally:
        proc.terminate()
        proc.wait(timeout=10)


def test_operator_flow_in_real_browser(server: tuple[str, str]) -> None:
    base, token = server
    expect = sync_api.expect
    problems: list[str] = []
    with sync_api.sync_playwright() as p:
        browser = p.chromium.launch()
        # o fluxo confere rótulos em português; o idioma da interface segue o do navegador
        page = browser.new_page(locale="pt-BR")
        page.on(
            "console",
            lambda m: (
                problems.append(f"{m.type}: {m.text}") if m.type in {"error", "warning"} else None
            ),
        )
        page.on("pageerror", lambda e: problems.append(f"pageerror: {e}"))

        page.goto(base + "/")
        page.get_by_label("Token da API").fill(token)
        page.get_by_role("button", name="Entrar").click()
        expect(page.get_by_text("pronto")).to_be_visible()

        page.get_by_role("button", name="Preparar avaliação do laboratório").click()
        page.get_by_label("Modo do laboratório").select_option("vulnerable")
        page.get_by_role("button", name="Revisar plano").click()
        expect(page.get_by_text("Testes (4 executam, 0 não)", exact=False)).to_be_visible()
        page.get_by_role("button", name="Aprovar e executar").click()
        expect(page.get_by_text("concluída")).to_be_visible(timeout=30_000)
        expect(page.get_by_text("Cobertura por categoria")).to_be_visible()
        expect(page.get_by_text("Findings (3)")).to_be_visible()

        page.locator("a[href^='#/findings/']").first.click()
        expect(page.get_by_test_id("evidence")).to_contain_text("controle negativo")
        page.get_by_label("Novo estado").select_option("confirmed")
        page.get_by_label("Justificativa").fill("reproduzido no laboratório")
        page.get_by_role("button", name="Registrar decisão").click()
        expect(page.get_by_text("“reproduzido no laboratório”")).to_be_visible()

        # Segredos: só escrita; o valor não volta para a página.
        value = "-".join(("e2e", "valor", "sintetico", "0001"))
        page.get_by_role("link", name="Segredos").click()
        page.get_by_label("Nome").fill("e2e-token")
        page.get_by_label("Valor").fill(value)
        page.get_by_role("button", name="Cadastrar segredo").click()
        expect(page.get_by_test_id("secrets")).to_contain_text("e2e-token")
        expect(page.get_by_label("Valor")).to_have_value("")
        assert value not in page.content()
        page.get_by_role("button", name="Apagar").click()
        page.get_by_role("button", name="Confirmar exclusão").click()
        expect(page.get_by_text("Nenhum segredo cadastrado.")).to_be_visible()

        _check_catalog_and_reports(page)
        _check_guided_target_and_settings(page, base)
        _check_recorder(page, base)

        page.get_by_role("button", name="Sair").click()
        expect(page.get_by_role("heading", name="Primeiro acesso")).to_be_visible()
        browser.close()
    assert problems == []


def test_interface_language_follows_browser_and_selector(server: tuple[str, str]) -> None:
    base, token = server
    expect = sync_api.expect
    with sync_api.sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(locale="en-US")
        seen: list[str] = []
        page.on("request", lambda r: seen.append(r.headers.get("accept-language", "")))
        page.goto(base + "/")
        expect(page.get_by_label("API token")).to_be_visible()
        expect(page.locator("html")).to_have_attribute("lang", "en")

        page.get_by_label("Language").select_option("ru")
        expect(page.get_by_label("Токен API")).to_be_visible()
        page.get_by_label("Токен API").fill(token)
        page.get_by_role("button", name="Войти").click()
        expect(page.get_by_label("Язык")).to_have_value("ru")

        page.reload()  # a escolha fica salva
        expect(page.get_by_label("Язык")).to_have_value("ru")
        browser.close()
    assert "ru" in seen  # a API recebe o idioma escolhido, não o do navegador


def _check_catalog_and_reports(page: Any) -> None:
    expect = sync_api.expect
    # Matriz de capacidades: rotas e testes vindos da API.
    page.get_by_role("link", name="Capacidades").click()
    expect(page.get_by_test_id("routes")).to_contain_text("model-target")
    expect(page.get_by_test_id("matrix")).to_contain_text("TGT-CTX-001")
    expect(page.get_by_test_id("matrix")).to_contain_text("condicional")

    # Catálogo: detalhes do teste e disponibilidade por rota.
    page.get_by_role("link", name="Catálogo", exact=True).click()
    page.get_by_label("Filtrar testes").fill("LAB-INJ")
    card = page.get_by_test_id("catalog-tests")
    expect(card).to_contain_text("LAB-INJ-001")
    expect(card).not_to_contain_text("LAB-CTRL-001")
    expect(card).to_contain_text("http-lab")

    # Relatórios: a avaliação concluída aparece com exportação; o alvo mostra a tendência.
    page.get_by_role("link", name="Relatórios").click()
    reports = page.get_by_test_id("reports")
    expect(reports.get_by_role("button", name="Markdown")).to_be_visible()
    reports.locator("a[href^='#/targets/']").first.click()
    expect(page.get_by_test_id("history-summary")).to_contain_text("1 avaliação")
    expect(page.get_by_test_id("history")).to_contain_text("novo")


def _check_guided_target_and_settings(page: Any, base: str) -> None:
    expect = sync_api.expect
    # Editor guiado: um chat de staging configurado sem escrever JSON, validado sem gravar.
    page.goto(base + "/#/projects/laboratorio")
    page.get_by_label("Identificador").fill("chat-stg")
    page.get_by_label("Nome", exact=True).fill("Chat de staging")
    page.get_by_label("Responsável (dono do sistema)").fill("Equipe do chat")
    page.get_by_label("Ambiente").select_option("staging")
    page.get_by_label("URL base").fill("https://chat.example.test/")
    page.get_by_label("Endpoint do chat").fill("https://chat.example.test/api/chat")
    page.get_by_role("button", name="Validar").click()
    validation = page.get_by_test_id("validation")
    expect(validation).to_contain_text("válido")
    expect(validation).to_contain_text("--allow-environment staging")
    expect(validation).to_contain_text("TGT-INJ-001")
    page.get_by_role("button", name="Editar como JSON").click()
    expect(page.get_by_label("Perfil HTTP (JSON)")).to_have_value(re.compile(r"\{\{message\}\}"))
    page.get_by_role("button", name="Criar alvo").click()
    expect(page.get_by_role("link", name="Chat de staging")).to_be_visible()

    # Configurações: só leitura, com a opção do serve que muda cada uma.
    page.get_by_role("link", name="Configurações").click()
    settings = page.get_by_test_id("settings")
    expect(settings).to_contain_text("Ambientes avaliáveis")
    expect(settings).to_contain_text("--allow-environment")


def _check_recorder(page: Any, base: str) -> None:
    expect = sync_api.expect
    # Recorder: um chat de laboratório sem test IDs, configurado sem editar código (M5).
    page.goto(base + "/#/projects/laboratorio")
    page.get_by_label("Identificador").fill("chat-web")
    page.get_by_label("Nome", exact=True).fill("Chat web")
    page.get_by_label("Responsável (dono do sistema)").fill("Equipe do chat")
    page.get_by_label("Canal").select_option("browser")
    page.get_by_label("URL base").fill("http://lab.secforge.test/")
    page.get_by_role("button", name="Criar alvo").click()
    page.get_by_role("link", name="Chat web").click()
    expect(page.get_by_test_id("browser-profile")).to_contain_text("perfil padrão")
    page.get_by_role("link", name="Gravar perfil (Recorder)").click()

    page.get_by_label("Página do chat").select_option("http://lab-chat.secforge.test/chat/semantic")
    page.get_by_role("button", name="Inspecionar página").click()
    expect(page.get_by_test_id("recorder-inspect")).to_contain_text("elementos encontrados")
    expect(page.get_by_label("Campo de mensagem")).to_contain_text("Sua pergunta")
    page.get_by_role("button", name="Demonstrar com a mensagem de calibração").click()
    demo = page.get_by_test_id("recorder-demo")
    expect(demo).to_contain_text("sua mensagem")
    expect(demo).to_contain_text("Assistente")
    page.get_by_role("button", name="Calibrar").click()
    calibration = page.get_by_test_id("recorder-calibration")
    expect(calibration).to_contain_text("a resposta do assistente foi capturada", timeout=30_000)
    page.get_by_role("button", name="Aprovar perfil").click()
    expect(page.get_by_test_id("recorder-approved")).to_contain_text("Versão 1 aprovada")

    page.get_by_role("link", name="Voltar ao alvo").click()
    expect(page.get_by_test_id("browser-profile")).to_contain_text("Versão 1")
    expect(page.get_by_test_id("browser-profile")).to_contain_text('papel article "Assistente"')
    page.get_by_role("link", name="Nova avaliação").click()
    page.get_by_label("Canal").select_option("browser")
    page.get_by_role("button", name="Revisar plano").click()
    note = page.get_by_text("Perfil de browser aprovado pelo Recorder", exact=False)
    expect(note).to_be_visible()
