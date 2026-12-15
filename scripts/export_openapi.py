"""Exporta o OpenAPI da API para `web/openapi.json`, de onde a UI gera o cliente tipado.

Uso: `uv run python scripts/export_openapi.py [--check]`. Com `--check`, sai com 1 se o
arquivo estiver desatualizado (um teste e o CI conferem).
"""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "web" / "openapi.json"


def render() -> str:
    from secforge.api import create_app  # noqa: PLC0415
    from secforge.catalog import load_catalog  # noqa: PLC0415
    from secforge.store import Store  # noqa: PLC0415

    with tempfile.TemporaryDirectory() as tmp:
        store = Store.open(Path(tmp))
        try:
            schema = create_app(store, load_catalog(), Path(tmp), run_worker=False).openapi()
        finally:
            store.close()
    return json.dumps(schema, indent=2, ensure_ascii=False, sort_keys=True) + "\n"


def main() -> int:
    content = render()
    if "--check" in sys.argv:
        if not OUTPUT.exists() or OUTPUT.read_text(encoding="utf-8") != content:
            print("web/openapi.json desatualizado: rode scripts/export_openapi.py")
            return 1
        print("openapi em dia")
        return 0
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(content, encoding="utf-8")
    print(f"gravado {OUTPUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
