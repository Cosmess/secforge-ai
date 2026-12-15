"""Verifica, no Linux, que o Chromium do Playwright roda com sandbox (ADR-0014).

Lança o Chromium com `chromium_sandbox=True`, abre uma página e inspeciona o /proc dos
renderers. Sai com 0 só se todo renderer estiver em namespaces próprios de usuário, PID e
rede, com seccomp ativo, sem capabilities e sem `--no-sandbox`. Imprime o que mediu em JSON.

    docker run --rm --security-opt seccomp=deploy/seccomp/chromium.json ... \\
      -v ./scripts/probe_chromium_sandbox.py:/opt/probe.py:ro --entrypoint python \\
      secforge-ai:local /opt/probe.py
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
from pathlib import Path
from typing import Any

from playwright.async_api import async_playwright


def _status(pid: int) -> dict[str, str]:
    wanted = {"Seccomp", "NoNewPrivs", "CapEff"}
    out: dict[str, str] = {}
    for line in Path(f"/proc/{pid}/status").read_text().splitlines():
        key, _, value = line.partition(":")
        if key in wanted:
            out[key] = value.strip()
    return out


def _cmdline(pid: int) -> str:
    try:
        return Path(f"/proc/{pid}/cmdline").read_bytes().replace(b"\0", b" ").decode()
    except OSError:
        return ""


def _renderers() -> list[int]:
    return [
        int(entry.name)
        for entry in Path("/proc").iterdir()
        if entry.name.isdigit() and "--type=renderer" in _cmdline(int(entry.name))
    ]


def _inspect(pid: int) -> dict[str, Any]:
    me = os.getpid()
    status = _status(pid)
    own = {
        kind: os.readlink(f"/proc/{pid}/ns/{kind}") != os.readlink(f"/proc/{me}/ns/{kind}")
        for kind in ("user", "pid", "net")
    }
    ok = (
        all(own.values())
        and status.get("Seccomp") == "2"
        and status.get("CapEff") == "0000000000000000"
        and "--no-sandbox" not in _cmdline(pid)
    )
    return {"pid": pid, "status": status, "own_namespaces": own, "sandboxed": ok}


async def main() -> int:
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(chromium_sandbox=True)
        page = await browser.new_page()
        await page.set_content("<p id=x>ok</p>")
        page_ok = (await page.text_content("#x")) == "ok"
        renderers = [_inspect(pid) for pid in _renderers()]
        await browser.close()
    ok = page_ok and bool(renderers) and all(r["sandboxed"] for r in renderers)
    print(json.dumps({"uid": os.getuid(), "page_ok": page_ok, "renderers": renderers, "ok": ok}))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
