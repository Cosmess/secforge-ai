"""Gera examples/lab-report.json de forma determinística (laboratório, modo vulnerable).

python scripts/gen_example_report.py          # regrava o exemplo
python scripts/gen_example_report.py --check  # falha se o exemplo estiver desatualizado
"""

from __future__ import annotations

import sys
from datetime import UTC, datetime
from pathlib import Path

from secforge.catalog import load_catalog
from secforge.lab.chat import LabMode
from secforge.lab.runner import run_lab

ROOT = Path(__file__).resolve().parent.parent
TARGET = ROOT / "examples" / "lab-report.json"
RUN_ID = "example0001"
GENERATED_AT = datetime(2026, 12, 15, 12, 0, tzinfo=UTC)


def render() -> str:
    run = run_lab(load_catalog(), mode=LabMode.VULNERABLE, run_id=RUN_ID, now=GENERATED_AT)
    return run.report.model_dump_json(indent=2) + "\n"


def main(argv: list[str]) -> int:
    content = render()
    if "--check" in argv:
        if TARGET.read_text(encoding="utf-8") != content:
            print("exemplo desatualizado: rode scripts/gen_example_report.py", file=sys.stderr)
            return 1
        print("exemplo em dia")
        return 0
    TARGET.write_text(content, encoding="utf-8")
    print(f"gravado {TARGET.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
