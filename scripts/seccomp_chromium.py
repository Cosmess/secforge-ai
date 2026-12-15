"""Gera deploy/seccomp/chromium.json a partir do perfil padrão do Moby (ADR-0014).

O perfil derivado é o padrão do Docker com uma única regra a mais, que libera os syscalls
de que o sandbox de namespaces do Chromium precisa. Uso:

    python scripts/seccomp_chromium.py          # regrava chromium.json
    python scripts/seccomp_chromium.py --check  # falha se chromium.json estiver desatualizado

Para atualizar a base: baixe seccomp/default.json de github.com/moby/profiles num commit
fixado, grave em deploy/seccomp/moby-default.json, atualize UPSTREAM em
deploy/seccomp/README.md e rode este script.
"""

from __future__ import annotations

import copy
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
BASE = ROOT / "deploy" / "seccomp" / "moby-default.json"
TARGET = ROOT / "deploy" / "seccomp" / "chromium.json"

CHROMIUM_RULE: dict[str, Any] = {
    "names": ["chroot", "clone", "unshare"],
    "action": "SCMP_ACT_ALLOW",
    "comment": (
        "secforge: sandbox de namespaces do Chromium (user/pid/net namespace e chroot) "
        "sem CAP_SYS_ADMIN; ver docs/adr/0014-chromium-em-container.md"
    ),
}


def build(base: dict[str, Any]) -> dict[str, Any]:
    profile = copy.deepcopy(base)
    profile["syscalls"].append(CHROMIUM_RULE)
    return profile


def render(base_path: Path = BASE) -> str:
    base = json.loads(base_path.read_text(encoding="utf-8"))
    return json.dumps(build(base), indent=1, ensure_ascii=False) + "\n"


def main(argv: list[str]) -> int:
    content = render()
    if "--check" in argv:
        if TARGET.read_text(encoding="utf-8") != content:
            print("chromium.json desatualizado: rode scripts/seccomp_chromium.py", file=sys.stderr)
            return 1
        print("chromium.json em dia")
        return 0
    TARGET.write_text(content, encoding="utf-8")
    print(f"gravado {TARGET.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
