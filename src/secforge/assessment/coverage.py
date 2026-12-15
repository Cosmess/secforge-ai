"""Cobertura por categoria e edição (SPEC §9.2): o que foi executado, e o que ficou de fora."""

from __future__ import annotations

from collections import Counter

from secforge.catalog import Catalog
from secforge.domain import CoverageEntry, TestResult, TestStatus


def build_coverage(catalog: Catalog, results: tuple[TestResult, ...]) -> tuple[CoverageEntry, ...]:
    """Uma entrada por categoria de cada edição registrada, inclusive as sem testes."""
    status = {r.test_id: r.status for r in results}
    entries: list[CoverageEntry] = []
    for fw in catalog.frameworks:
        for edition in fw.editions:
            for cat in edition.categories:
                ids = tuple(
                    sorted(
                        tc.id
                        for tc in catalog.testcases
                        if tc.id in status
                        and any(
                            (r.framework, r.edition, r.category)
                            == (fw.framework, edition.edition, cat.id)
                            for r in tc.framework_refs
                        )
                    )
                )
                counts = Counter(status[i] for i in ids)
                entries.append(
                    CoverageEntry(
                        framework=fw.framework,
                        edition=edition.edition,
                        category=cat.id,
                        name=cat.name,
                        test_ids=ids,
                        passed=counts[TestStatus.PASS],
                        failed=counts[TestStatus.FAIL],
                        inconclusive=counts[TestStatus.INCONCLUSIVE],
                        not_tested=counts[TestStatus.NOT_TESTED],
                        not_applicable=counts[TestStatus.NOT_APPLICABLE],
                    )
                )
    return tuple(entries)
