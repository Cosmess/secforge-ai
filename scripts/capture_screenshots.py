"""Gera as capturas de tela da documentação, nos quatro idiomas da interface.

Sobe `secforge-ai serve` num diretório temporário, percorre o fluxo do laboratório sintético no
Chromium e grava `docs/img/<idioma>/<tela>.png`. Só dados sintéticos: o laboratório embutido, sem
alvo real, segredo ou rede externa. O token fica só na sessão do navegador e nunca aparece numa
captura (a tela de acesso é fotografada vazia).

    npm --prefix web run build
    uv run python scripts/capture_screenshots.py
"""

from __future__ import annotations

import re
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

from playwright.sync_api import Page, expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
UI_DIR = ROOT / "web" / "dist"
OUT = ROOT / "docs" / "img"
LOCALES = ("pt-BR", "en", "zh-CN", "ru")
VIEWPORT = {"width": 1280, "height": 820}
LANGUAGE = "select:has(option[value='ru'])"  # o seletor de idioma, em qualquer idioma


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port: int = s.getsockname()[1]
        return port


def _serve(data_dir: Path, port: int, log: Path) -> tuple[subprocess.Popen[bytes], str]:
    with log.open("w") as err:
        proc = subprocess.Popen(  # noqa: S603 - argumentos fixos
            [
                sys.executable,
                "-m",
                "secforge.cli.app",
                "serve",
                "--data-dir",
                str(data_dir),
                "--port",
                str(port),
                "--ui-dir",
                str(UI_DIR),
            ],
            stdout=subprocess.DEVNULL,
            stderr=err,
            env={"PATH": "/usr/bin:/bin", "SECFORGE_LANG": "pt-BR", "HOME": str(data_dir)},
        )
    for _ in range(200):
        text = log.read_text()
        match = re.search(r"guarde em local seguro\):\n\s+(\S+)", text)
        if match and "Uvicorn running" in text:
            return proc, match.group(1)
        time.sleep(0.1)
    proc.terminate()
    raise SystemExit(f"o servidor não subiu:\n{log.read_text()}")


def _shoot(page: Page, name: str) -> None:
    """Fotografa a tela atual em cada idioma, trocando pelo seletor (sem recarregar)."""
    for locale in LOCALES:
        page.locator(LANGUAGE).first.select_option(locale)
        expect(page.locator("html")).to_have_attribute("lang", locale)
        page.wait_for_timeout(700)  # a interface busca de novo os dados no idioma novo
        target = OUT / locale / f"{name}.png"
        target.parent.mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(target))
        print(f"gravado {target.relative_to(ROOT)}")
    page.locator(LANGUAGE).first.select_option("pt-BR")


def _flow(page: Page, base: str, token: str) -> None:
    page.goto(base + "/")
    expect(page.get_by_label("Token da API")).to_be_visible()
    _shoot(page, "login")

    page.get_by_label("Token da API").fill(token)
    page.get_by_role("button", name="Entrar").click()
    expect(page.get_by_text("pronto")).to_be_visible()
    _shoot(page, "system")

    page.get_by_role("button", name="Preparar avaliação do laboratório").click()
    page.get_by_label("Modo do laboratório").select_option("vulnerable")
    page.get_by_role("button", name="Revisar plano").click()
    expect(page.get_by_text("Testes (4 executam, 0 não)", exact=False)).to_be_visible()
    _shoot(page, "plan")

    page.get_by_role("button", name="Aprovar e executar").click()
    expect(page.get_by_text("concluída")).to_be_visible(timeout=60_000)
    expect(page.get_by_text("Findings (3)")).to_be_visible()
    page.wait_for_timeout(500)
    _shoot(page, "assessment")

    page.locator("a[href^='#/findings/']").first.click()
    expect(page.get_by_test_id("evidence")).to_contain_text("controle negativo")
    _shoot(page, "finding")

    for route, name in (("#/capabilities", "capabilities"),):
        page.goto(base + "/" + route)
        page.wait_for_load_state("networkidle")
        _shoot(page, name)


def main() -> int:
    if not (UI_DIR / "index.html").is_file():
        print("build da UI ausente: npm --prefix web run build", file=sys.stderr)
        return 2
    with tempfile.TemporaryDirectory(prefix="secforge-shots-") as tmp:
        port = _free_port()
        proc, token = _serve(Path(tmp) / "data", port, Path(tmp) / "serve.log")
        problems: list[str] = []
        try:
            with sync_playwright() as p:
                browser = p.chromium.launch()
                page = browser.new_page(viewport=VIEWPORT, locale="pt-BR", color_scheme="dark")

                def console(message: Any) -> None:
                    if message.type in {"error", "warning"}:
                        problems.append(f"{message.type}: {message.text}")

                page.on("console", console)
                _flow(page, f"http://127.0.0.1:{port}", token)
                browser.close()
        finally:
            proc.terminate()
            proc.wait(timeout=10)
        if problems:
            print("\n".join(problems), file=sys.stderr)
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
