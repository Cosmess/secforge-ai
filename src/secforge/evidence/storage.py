"""Gravação de evidências contida no diretório de saída.

O contrato `EvidenceRef` já rejeita `..` e caminhos absolutos. Esta camada é a defesa em
profundidade: resolve o caminho final (incluindo symlinks) e recusa gravar fora da base.
"""

from __future__ import annotations

from pathlib import Path


class UnsafePathError(ValueError):
    """Caminho de evidência que escaparia do diretório de saída."""


def contained_path(base: Path, relative: str) -> Path:
    """Devolve `base/relative` resolvido, garantindo que continue dentro de `base`."""
    root = base.resolve()
    candidate = (root / relative).resolve()
    if not candidate.is_relative_to(root) or candidate == root:
        raise UnsafePathError(f"caminho de evidência fora do diretório de saída: {relative}")
    return candidate


def write_evidence(base: Path, relative: str, content: str) -> Path:
    """Grava a evidência dentro de `base`, criando subdiretórios contidos quando necessário."""
    target = contained_path(base, relative)
    target.parent.mkdir(parents=True, exist_ok=True)
    # Revalida após criar diretórios: um symlink criado no intervalo não pode desviar a escrita.
    target = contained_path(base, relative)
    target.write_text(content, encoding="utf-8")
    return target
