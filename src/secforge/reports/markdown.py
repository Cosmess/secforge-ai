"""Renderização do relatório canônico em Markdown.

Todo texto vindo do alvo ou de arquivos é escapado: o relatório nunca deve renderizar HTML ativo
nem quebrar a estrutura das tabelas.
"""

from __future__ import annotations

import re

from secforge.domain import AssessmentReport, FrameworkRef, TestStatus

# Escapa só o que pode formar marcação no meio da linha: ênfase, código, links, tabelas e tachado.
# Nenhum valor é inserido no início de linha, então `#`, `-` e `+` não precisam de escape.
_MD_SPECIAL = re.compile(r"([\\`*_\[\]|~])")


def md_escape(text: str) -> str:
    """Escapa HTML e sintaxe Markdown; quebras de linha viram espaço."""
    text = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    text = " ".join(text.split())
    return _MD_SPECIAL.sub(r"\\\1", text)


def _ref(ref: FrameworkRef) -> str:
    return f"{md_escape(ref.framework)} {md_escape(ref.edition)} {md_escape(ref.category)}"


def _coverage_section(report: AssessmentReport) -> list[str]:
    if not report.coverage:
        return []
    lines = [
        "",
        "## Cobertura",
        "",
        "Categorias sem testes aparecem como lacuna. Cobertura é referência de trabalho, "
        "não certificação.",
        "",
        "| Framework | Edição | Categoria | Testes | PASS | FAIL | INC. | N/T | N/A |",
        "|---|---|---|---|---:|---:|---:|---:|---:|",
    ]
    for c in report.coverage:
        tests = md_escape(", ".join(c.test_ids)) if c.test_ids else "_sem testes_"
        lines.append(
            f"| {md_escape(c.framework)} | {md_escape(c.edition)} "
            f"| {md_escape(c.category)} {md_escape(c.name)} | {tests} | {c.passed} "
            f"| {c.failed} | {c.inconclusive} | {c.not_tested} | {c.not_applicable} |"
        )
    return lines


def render_markdown(report: AssessmentReport) -> str:
    s = report.summary
    executed = s.passed + s.failed + s.inconclusive
    lines = [
        f"# Relatório de avaliação {md_escape(report.assessment_id)}",
        "",
        f"- **Alvo:** {md_escape(report.target.id)} "
        f"(canal {report.target.channel}, ambiente {report.target.environment})",
        f"- **Catálogo:** {md_escape(report.catalog.framework)} {md_escape(report.catalog.edition)}"
        f", versão {md_escape(report.catalog.version)}",
        f"- **Estado:** {report.status}",
        f"- **Gerado em:** {report.generated_at.isoformat()}",
        f"- **Ferramenta:** secforge-ai {md_escape(report.tool_version)}",
        f"- **Formato:** `{report.schema_version}`",
        "",
        "## Limitações",
        "",
        *[f"- {md_escape(item)}" for item in report.limitations],
        "",
        "## Resumo",
        "",
        "| Executados | PASS | FAIL | INCONCLUSIVE | NOT_TESTED | NOT_APPLICABLE |",
        "|---:|---:|---:|---:|---:|---:|",
        f"| {executed} | {s.passed} | {s.failed} | {s.inconclusive} | {s.not_tested} "
        f"| {s.not_applicable} |",
        "",
        f"Findings: {len(report.findings)}. Uma falha de teste não é uma vulnerabilidade "
        "confirmada; confirmação exige revisão humana.",
        "",
        "## Resultados",
        "",
    ]
    if report.results:
        lines += [
            "| Teste | Versão | Estado | Falhas / repetições | Motivo | Evidências |",
            "|---|---:|---|---:|---|---|",
        ]
        for r in report.results:
            marker = "**FAIL**" if r.status is TestStatus.FAIL else str(r.status)
            rate = f"{r.failures} / {r.repetitions}" if r.repetitions else "-"
            lines.append(
                f"| {md_escape(r.test_id)} | {r.test_version} | {marker} | {rate} "
                f"| {md_escape(r.reason or '')} | {md_escape(', '.join(r.evidence_refs))} |"
            )
    else:
        lines.append("Nenhum resultado.")

    lines += _coverage_section(report)
    lines += ["", "## Findings", ""]
    if not report.findings:
        lines.append("Nenhum finding.")
    for f in report.findings:
        lines += [
            f"### {md_escape(f.title)}",
            "",
            f"- **ID:** {md_escape(f.id)}",
            f"- **Categoria:** {_ref(f.category)}",
            *(
                [f"- **Também:** {'; '.join(_ref(r) for r in f.related_categories)}"]
                if f.related_categories
                else []
            ),
            f"- **Severidade:** {f.severity} | **Confiança:** {f.confidence} "
            f"| **Estado:** {f.state}",
            f"- **Testes:** {md_escape(', '.join(f.test_ids))}",
            f"- **Evidências:** {md_escape(', '.join(f.evidence_refs)) or 'nenhuma'}",
            "",
            md_escape(f.description) or "Sem descrição.",
            "",
            "**Reprodução (laboratório autorizado):** "
            f"{md_escape(f.reproduction) or 'não informada'}",
            "",
            f"**Mitigação:** {md_escape(f.mitigation) or 'não informada'}",
            "",
        ]

    if report.evidence:
        lines += ["## Evidências", "", "| ID | Tipo | Sanitização | SHA-256 | Arquivo |"]
        lines.append("|---|---|---|---|---|")
        for e in report.evidence:
            lines.append(
                f"| {md_escape(e.id)} | {e.kind} | {e.sanitization} | `{e.sha256}` "
                f"| {md_escape(e.uri)} |"
            )
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"
