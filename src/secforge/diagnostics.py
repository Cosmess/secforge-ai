"""Verificações da instalação, compartilhadas pelo `doctor` da CLI e por `/v1/system`."""

from __future__ import annotations

import importlib.util
import sys
from dataclasses import dataclass

from secforge.catalog import CatalogError, load_catalog
from secforge.i18n import tr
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
        detail = tr(
            "cli.doctor.catalog_detail",
            version=catalog.version,
            testcases=len(catalog.testcases),
            probes=len(catalog.probes),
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
            tr("cli.doctor.policy_ok") if policy_ok else tr("cli.doctor.policy_bad"),
        )
    )

    has_browser = importlib.util.find_spec("playwright") is not None
    checks.append(
        Check(
            "Extra browser",
            has_browser,
            tr("cli.doctor.browser_ok") if has_browser else tr("cli.doctor.browser_missing"),
            required=False,
        )
    )

    has_mcp = importlib.util.find_spec("mcp") is not None
    checks.append(
        Check(
            "Extra mcp",
            has_mcp,
            tr("cli.doctor.mcp_ok") if has_mcp else tr("cli.doctor.mcp_missing"),
            required=False,
        )
    )
    return checks


_LABELS = {
    "Dependências": "cli.doctor.check.dependencies",
    "Catálogo": "cli.doctor.check.catalog",
    "Política de escopo": "cli.doctor.check.policy",
    "Extra browser": "cli.doctor.check.browser",
    "Extra mcp": "cli.doctor.check.mcp",
    "Banco de dados": "cli.doctor.check.database",
    "Engine Promptfoo": "cli.doctor.check.promptfoo",
}


def check_label(name: str) -> str:
    """Nome da verificação para mostrar no terminal; o `name` fica como identificador estável."""
    key = _LABELS.get(name)
    return tr(key) if key else name
