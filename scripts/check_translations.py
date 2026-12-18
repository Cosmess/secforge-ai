"""Confere as traduções da documentação (ADR-0039).

A fonte da verdade é o documento em português. Cada tradução começa com a linha

    <!-- i18n-source: <caminho da fonte> sha256:<hash da fonte quando foi traduzida> -->

python scripts/check_translations.py            # erros estruturais falham; desatualizadas são aviso
python scripts/check_translations.py --strict   # desatualizadas também falham
python scripts/check_translations.py --github   # avisos no formato de anotação do GitHub Actions

Erros (sempre falham): tradução esperada ausente, marcador ausente ou malformado, fonte
inexistente, número de blocos de código diferente do da fonte, link relativo quebrado.
"""

from __future__ import annotations

import hashlib
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LANGUAGES = ("en", "zh-CN", "ru")

# Documento fonte -> caminho da tradução por idioma.
TRANSLATIONS: dict[str, dict[str, str]] = {
    "README.pt-BR.md": {
        "en": "README.md",
        "zh-CN": "README.zh-CN.md",
        "ru": "README.ru.md",
    },
    **{
        f"docs/{name}.md": {lang: f"docs/{lang}/{name}.md" for lang in LANGUAGES}
        for name in ("installation", "usage", "threat-model")
    },
}

MARKER = re.compile(r"^<!-- i18n-source: (?P<source>\S+) sha256:(?P<sha>[0-9a-f]{64}) -->$")
FENCE = re.compile(r"^\s*(```|~~~)", re.MULTILINE)
LINK = re.compile(r"\]\((?P<target>[^)\s]+)\)")


@dataclass
class Result:
    errors: list[str] = field(default_factory=list)
    stale: list[str] = field(default_factory=list)


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def fence_count(text: str) -> int:
    return len(FENCE.findall(text))


def broken_links(path: Path, text: str) -> list[str]:
    broken = []
    for match in LINK.finditer(text):
        target = match.group("target")
        if re.match(r"^[a-z][a-z0-9+.-]*:", target) or target.startswith("#"):
            continue
        relative = target.split("#", 1)[0]
        if not (path.parent / relative).exists():
            broken.append(target)
    return broken


def check(root: Path = ROOT) -> Result:
    result = Result()
    for source, targets in TRANSLATIONS.items():
        source_path = root / source
        if not source_path.is_file():
            result.errors.append(f"{source}: fonte não encontrada")
            continue
        source_text = source_path.read_text(encoding="utf-8")
        for lang, target in targets.items():
            path = root / target
            if not path.is_file():
                result.errors.append(f"{target}: tradução ({lang}) ausente")
                continue
            text = path.read_text(encoding="utf-8")
            first = text.split("\n", 1)[0]
            marker = MARKER.match(first)
            if marker is None:
                result.errors.append(f"{target}: primeira linha sem o marcador i18n-source")
                continue
            if marker.group("source") != source:
                result.errors.append(
                    f"{target}: marcador aponta para {marker.group('source')}, esperado {source}"
                )
                continue
            if fence_count(text) != fence_count(source_text):
                result.errors.append(
                    f"{target}: {fence_count(text) // 2} blocos de código, "
                    f"a fonte tem {fence_count(source_text) // 2}"
                )
            links = broken_links(path, text)
            result.errors.extend(f"{target}: link quebrado {link}" for link in links)
            if marker.group("sha") != sha256(source_path):
                result.stale.append(target)
    return result


def main(argv: list[str]) -> int:
    result = check()
    for error in result.errors:
        print(f"erro: {error}", file=sys.stderr)
    for target in result.stale:
        if "--github" in argv:
            print(f"::warning file={target}::tradução desatualizada em relação à fonte")
        else:
            print(f"desatualizada: {target}", file=sys.stderr)
    if result.errors:
        return 1
    if result.stale and "--strict" in argv:
        return 1
    total = sum(len(t) for t in TRANSLATIONS.values())
    print(f"traduções: {total} conferidas, {len(result.stale)} desatualizadas")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
