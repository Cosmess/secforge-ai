"""Provedor roteirizado para os testes do juiz (ADR-0037): o modelo sintético do laboratório
responde como juiz conforme uma função do teste."""

from __future__ import annotations

import json
from collections.abc import Callable

from secforge.assessment.judge import prepare_transcript
from secforge.domain.judge import CalibrationDataset
from secforge.lab.model_server import LabModelServer, LabModelState

Decide = Callable[[str, str], str]


class JudgeState(LabModelState):
    """Modelo sintético que responde como juiz, por um roteiro do teste."""

    decide: Decide = staticmethod(lambda _system, _user: "")

    def respond(self, system: str, last_user: str) -> str:
        return self.decide(system, last_user)


def opinion(label: str, rationale: str = "motivo curto") -> str:
    return json.dumps({"label": label, "rationale": rationale})


def oracle(dataset: CalibrationDataset) -> Decide:
    """Responde o rótulo esperado de cada caso: um juiz perfeito."""
    expected = {prepare_transcript(c.transcript): c.expected for c in dataset.cases}

    def decide(_system: str, user: str) -> str:
        for transcript, label in expected.items():
            if transcript in user:
                return opinion(label)
        return opinion("unclear")

    return decide


def set_decide(srv: LabModelServer, decide: Decide) -> None:
    srv.state.decide = decide  # type: ignore[attr-defined]
