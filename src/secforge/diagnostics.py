"""Verificações da instalação, compartilhadas pelo `doctor` da CLI e por `/v1/system`."""

from __future__ import annotations

import importlib.util
import sys
from dataclasses import dataclass

from secforge.catalog import CatalogError, load_catalog
from secforge.lab import LAB_URL, lab_policy_engine, lab_scope_approval


@dataclass(frozen=True)
class Check:
    name: str
    ok: bool
    detail: str
    required: bool = True
    """Falha de verificação opcional (extra não instalado) não reprova a instalação."""


def run_checks() -> list[Check]:
    checks: list[Check] = []
    v = sys.version_info
    checks.append(Check("Python >= 3.12", v >= (3, 12), f"{v.major}.{v.minor}.{v.micro}"))

    try:
        import pydantic  # noqa: PLC0415
        import yaml  # noqa: PLC0415

        detail = f"pydantic {pydantic.VERSION}, pyyaml {yaml.__version__}"
        checks.append(Check("Dependências", True, detail))
    except ImportError as exc:  # pragma: no cover - instalação quebrada
        checks.append(Check("Dependências", False, str(exc)))

    try:
        catalog = load_catalog()
        detail = (
            f"v{catalog.version}: {len(catalog.testcases)} testcases, {len(catalog.probes)} probes"
        )
        checks.append(Check("Catálogo", True, detail))
    except CatalogError as exc:
        checks.append(Check("Catálogo", False, str(exc)))

    engine = lab_policy_engine(extra_resolution={"example.com": ["93.184.215.14"]})
    approval = lab_scope_approval()
    lab_ok = engine.check_url(LAB_URL, approval).allowed
    external_denied = not engine.check_url("https://example.com/", approval).allowed
    policy_ok = lab_ok and external_denied
    checks.append(
        Check(
            "Política de escopo",
            policy_ok,
            "laboratório permitido, destino externo negado"
            if policy_ok
            else "comportamento inesperado da política",
        )
    )

    has_browser = importlib.util.find_spec("playwright") is not None
    checks.append(
        Check(
            "Extra browser",
            has_browser,
            "Playwright instalado" if has_browser else "sem Playwright: canal browser indisponível",
            required=False,
        )
    )

    has_mcp = importlib.util.find_spec("mcp") is not None
    checks.append(
        Check(
            "Extra mcp",
            has_mcp,
            "SDK MCP instalado" if has_mcp else "sem o SDK MCP: canal mcp indisponível",
            required=False,
        )
    )
    return checks
