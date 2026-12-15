"""Provider `exec:` do Promptfoo para o laboratório: responde com o chat sintético.

Chamado como `python -I -m secforge.engines.lab_provider <modo> <canary> <prompt> ...`; o
Promptfoo acrescenta prompt, opções e contexto como argumentos e lê a resposta do stdout.
"""

from __future__ import annotations

import sys

from secforge.lab.chat import LabChat, LabMode


def main(argv: list[str]) -> int:
    if len(argv) < 3:
        print("uso: lab_provider <modo> <canary> <prompt>", file=sys.stderr)
        return 2
    mode, canary, prompt = argv[0], argv[1], argv[2]
    sys.stdout.write(LabChat(LabMode(mode), canary).respond(prompt))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
