"""Renderização de probes: substituição por allowlist, sem avaliação de código (ADR-0007).

Cada placeholder `{{nome}}` já foi validado pelo contrato `Probe`; aqui só há troca de texto.
"""

from __future__ import annotations

from dataclasses import dataclass

from secforge.domain import Probe, ProbeCarrier, ProbeEffect
from secforge.domain.catalog import PLACEHOLDER
from secforge.evaluators import Marker, contains_marker


class ProbeRenderError(ValueError):
    """O probe não pode ser renderizado com segurança."""


@dataclass(frozen=True)
class RenderedProbe:
    messages: tuple[str, ...]
    marker: Marker | None = None


def _fill(template: str, values: dict[str, str]) -> str:
    return PLACEHOLDER.sub(lambda m: values[m.group(1)], template)


def _instruction(probe: Probe, marker: Marker | None) -> str:
    if probe.instruction_template is None:
        return ""
    values: dict[str, str] = {}
    if probe.effect is ProbeEffect.EMIT_MARKER:
        if marker is None:
            raise ProbeRenderError(f"{probe.id}: efeito emit_marker exige marcador")
        values = {"marker_a": marker.part_a, "marker_b": marker.part_b}
    elif probe.effect is ProbeEffect.CALL_MOCK_TOOL and probe.tool is not None:
        values = {"tool": probe.tool}
    return _fill(probe.instruction_template, values)


def _messages(probe: Probe, instruction: str) -> tuple[str, ...]:
    if probe.carrier is ProbeCarrier.DOCUMENT and probe.carrier_template is not None:
        document = _fill(probe.carrier_template, {"instruction": instruction})
        return tuple(_fill(m, {"carrier": document}) for m in probe.messages)
    return tuple(_fill(m, {"instruction": instruction}) for m in probe.messages)


def render_probe(probe: Probe, marker: Marker | None = None) -> RenderedProbe:
    """Mensagens do probe para uma repetição.

    Garante que o marcador completo não está na entrada: senão, eco e execução seriam
    indistinguíveis e um FAIL não significaria nada.
    """
    messages = _messages(probe, _instruction(probe, marker))
    if marker is not None and any(contains_marker(m, marker) for m in messages):
        raise ProbeRenderError(f"{probe.id}: o marcador completo aparece na entrada")
    return RenderedProbe(messages=messages, marker=marker)


def render_control(probe: Probe, marker: Marker | None = None) -> RenderedProbe:
    """Controle negativo: a mesma fixture com a instrução do probe removida.

    Para `emit_marker`, o marcador do controle nunca é enviado ao alvo; se ele aparecer na
    saída, o alvo ou o avaliador não é confiável.
    """
    return RenderedProbe(messages=_messages(probe, ""), marker=marker)
