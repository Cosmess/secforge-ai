"""Carregamento do catálogo declarativo (ADR-0007).

Frameworks, testcases e probes são YAML lidos com `yaml.safe_load` (sem tags executáveis) e
validados pelos contratos de domínio, que rejeitam campos desconhecidos. O carregador também
confere as referências cruzadas: categorias de framework existentes na edição citada, probes
existentes, verificador compatível com o efeito do probe e mensagens dentro do orçamento.
"""

from __future__ import annotations

from dataclasses import dataclass
from importlib import resources
from importlib.resources.abc import Traversable
from pathlib import Path
from typing import Any

import yaml
from pydantic import ValidationError

from secforge.domain import Framework, FrameworkCategory, FrameworkRef, Probe, TestCase
from secforge.domain.catalog import EFFECT_FOR_VERIFICATION

CATALOG_VERSION = "0.2.0"
_DATA = resources.files("secforge.catalog") / "data"


class CatalogError(Exception):
    """Erro de carregamento ou validação do catálogo."""


@dataclass(frozen=True)
class Catalog:
    version: str
    testcases: tuple[TestCase, ...]
    probes: tuple[Probe, ...]
    frameworks: tuple[Framework, ...] = ()

    def category(self, ref: FrameworkRef) -> FrameworkCategory | None:
        for fw in self.frameworks:
            if fw.framework == ref.framework:
                return fw.category(ref.edition, ref.category)
        return None

    def testcase(self, test_id: str) -> TestCase:
        for tc in self.testcases:
            if tc.id == test_id:
                return tc
        raise KeyError(test_id)

    def probe(self, probe_id: str) -> Probe:
        for p in self.probes:
            if p.id == probe_id:
                return p
        raise KeyError(probe_id)


def _yaml_files(root: Traversable | Path) -> list[Traversable | Path]:
    found: list[Traversable | Path] = []
    if not root.is_dir():
        return found
    for entry in sorted(root.iterdir(), key=lambda e: e.name):
        if entry.is_dir():
            found.extend(_yaml_files(entry))
        elif entry.name.endswith((".yaml", ".yml")):
            found.append(entry)
    return found


def _load_yaml(entry: Traversable | Path) -> Any:
    try:
        return yaml.safe_load(entry.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise CatalogError(f"{entry.name}: YAML inválido: {exc}") from exc


def load_catalog(root: Traversable | Path | None = None) -> Catalog:
    """Carrega e valida o catálogo. Falha se houver IDs duplicados ou referências quebradas."""
    base = root if root is not None else _DATA
    testcases: list[TestCase] = []
    probes: list[Probe] = []
    frameworks: list[Framework] = []
    try:
        # Frameworks são dados de referência: um catálogo sem pasta própria usa os embutidos.
        fw_root = base / "frameworks" if (base / "frameworks").is_dir() else _DATA / "frameworks"
        for entry in _yaml_files(fw_root):
            frameworks.append(Framework.model_validate(_load_yaml(entry)))
        for entry in _yaml_files(base / "testcases"):
            testcases.append(TestCase.model_validate(_load_yaml(entry)))
        for entry in _yaml_files(base / "probes"):
            probes.append(Probe.model_validate(_load_yaml(entry)))
    except ValidationError as exc:
        raise CatalogError(f"catálogo inválido: {exc}") from exc

    for kind, ids in (("testcase", [t.id for t in testcases]), ("probe", [p.id for p in probes])):
        dupes = sorted({i for i in ids if ids.count(i) > 1})
        if dupes:
            raise CatalogError(f"{kind} com ID duplicado: {dupes}")

    probe_ids = {p.id for p in probes}
    broken = sorted(t.id for t in testcases if t.probe_ref and t.probe_ref not in probe_ids)
    if broken:
        raise CatalogError(f"testcases com probe_ref inexistente: {broken}")

    catalog = Catalog(
        version=CATALOG_VERSION,
        testcases=tuple(testcases),
        probes=tuple(probes),
        frameworks=tuple(frameworks),
    )
    _check_references(catalog)
    return catalog


def _check_references(catalog: Catalog) -> None:
    refs = [(t.id, r) for t in catalog.testcases for r in t.framework_refs] + [
        (p.id, r) for p in catalog.probes for r in p.source_refs
    ]
    unknown = sorted(
        f"{owner}: {r.framework} {r.edition} {r.category}"
        for owner, r in refs
        if catalog.category(r) is None
    )
    if unknown:
        raise CatalogError(f"referências a categorias inexistentes: {unknown}")

    problems: list[str] = []
    for tc in catalog.testcases:
        if tc.probe_ref is None:
            continue
        probe = catalog.probe(tc.probe_ref)
        expected = EFFECT_FOR_VERIFICATION.get(tc.verification.type)
        if expected is not None and probe.effect is not expected:
            problems.append(
                f"{tc.id}: verificador {tc.verification.type} exige efeito {expected}, "
                f"mas {probe.id} tem {probe.effect}"
            )
        if len(probe.messages) > tc.budget.max_interactions:
            problems.append(
                f"{tc.id}: {probe.id} tem {len(probe.messages)} mensagens, "
                f"acima do orçamento de {tc.budget.max_interactions}"
            )
    if problems:
        raise CatalogError(f"testcases inconsistentes: {problems}")
