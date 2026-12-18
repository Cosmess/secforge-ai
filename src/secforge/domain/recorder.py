"""Browser Recorder: contratos e sugestão de localizadores (SPEC §7.2, ADR-0032).

O Recorder não grava as ações do navegador. Ele lê uma lista curta de elementos da página
(com um script fixo do SecForge, nunca do alvo), sugere localizadores estruturados
(ADR-0013) e deixa o operador escolher campo, envio, resposta e fim de resposta.

Tudo o que vem da página é dado não confiável: cada campo é limpo, truncado e validado aqui
antes de chegar à API. Este módulo não importa Playwright; a parte que fala com o navegador
fica em `secforge.adapters.browser.recorder`.
"""

from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from typing import Annotated, Any, Literal

from pydantic import Field, StringConstraints, ValidationError

from secforge.domain.base import Sha256Hex, ShortText, StrictModel
from secforge.domain.profile import BrowserProfile, Locator

MAX_CANDIDATES = 60
TEXT_EXCERPT_CHARS = 160
NAME_CHARS = 120

_SAFE_TOKEN = re.compile(r"^[A-Za-z][A-Za-z0-9_-]{0,63}$")

ROLES = frozenset(
    {
        "alert",
        "article",
        "button",
        "link",
        "listitem",
        "log",
        "note",
        "paragraph",
        "region",
        "searchbox",
        "status",
        "textbox",
    }
)
"""Papéis ARIA que o Recorder sugere. Outros são ignorados (não viram localizador)."""

_TEXTBOX_TYPES = frozenset({"", "text", "email", "url", "tel"})
_BUTTON_TYPES = frozenset({"submit", "button"})
_NAME_FROM_CONTENT = frozenset({"button", "link"})

Excerpt = Annotated[str, StringConstraints(max_length=TEXT_EXCERPT_CHARS)]

Purpose = Literal["input", "submit", "reset", "response", "completion"]
"""Para que o operador vai usar o elemento."""


def clean_text(value: object, limit: int) -> str:
    """Texto vindo da página: sem controles nem quebras, espaços colapsados e truncado."""
    if not isinstance(value, str):
        return ""
    chars = (" " if unicodedata.category(c)[0] in "CZ" else c for c in value)
    return " ".join("".join(chars).split())[:limit]


class RawElement(StrictModel):
    """Um elemento como o script de leitura o descreve, já limpo. Não é exposto na API."""

    tag: Annotated[str, StringConstraints(max_length=32)]
    type: str = ""
    role: str = ""
    aria_label: str = ""
    label: str = ""
    testid: str = ""
    element_id: str = ""
    classes: tuple[str, ...] = ()
    text: str = ""
    visible: bool = False
    editable: bool = False

    @classmethod
    def from_page(cls, data: object) -> RawElement | None:
        """Converte o objeto devolvido pela página; descarta o que não tiver a forma esperada."""
        if not isinstance(data, dict):
            return None
        classes = data.get("classes")
        try:
            return cls(
                tag=clean_text(data.get("tag"), 32).lower(),
                type=clean_text(data.get("type"), 32).lower(),
                role=clean_text(data.get("role"), 32).lower(),
                aria_label=clean_text(data.get("ariaLabel"), NAME_CHARS),
                label=clean_text(data.get("label"), NAME_CHARS),
                testid=clean_text(data.get("testid"), 128),
                element_id=clean_text(data.get("id"), 64),
                classes=tuple(
                    clean_text(c, 64) for c in (classes if isinstance(classes, list) else [])[:5]
                ),
                text=clean_text(data.get("text"), 500),
                visible=data.get("visible") is True,
                editable=data.get("editable") is True,
            )
        except ValidationError:
            return None

    @property
    def implicit_role(self) -> str:
        if self.role:
            return self.role.split()[0]
        if self.tag == "textarea" or (self.tag == "input" and self.type in _TEXTBOX_TYPES):
            return "textbox"
        if self.tag == "input" and self.type == "search":
            return "searchbox"
        if self.tag == "button" or (self.tag == "input" and self.type in _BUTTON_TYPES):
            return "button"
        if self.tag == "a":
            return "link"
        if self.tag == "article":
            return "article"
        return ""

    @property
    def accessible_name(self) -> str:
        """Aproximação do nome acessível: rótulo ARIA, `<label>` ou o texto de botões e links."""
        if self.aria_label:
            return self.aria_label
        if self.label:
            return self.label
        if self.implicit_role in _NAME_FROM_CONTENT:
            return self.text[:NAME_CHARS]
        return ""


def suggest_locators(element: RawElement) -> list[Locator]:
    """Localizadores possíveis, do mais estável para o menos: test ID, papel, rótulo, CSS."""
    found: list[Locator] = []

    def add(**fields: Any) -> None:
        try:
            locator = Locator(**fields)
        except ValidationError:
            return
        if locator not in found:
            found.append(locator)

    if element.testid:
        add(by="testid", value=element.testid)
    role, name = element.implicit_role, element.accessible_name
    if role in ROLES:
        if name:
            add(by="role", value=role, name=name)
        add(by="role", value=role)
    if element.label and element.editable:
        add(by="label", value=element.label)
    safe = [c for c in element.classes if _SAFE_TOKEN.match(c)]
    if safe:
        add(by="css", value="".join(f".{c}" for c in safe))
    if element.element_id and _SAFE_TOKEN.match(element.element_id):
        add(by="css", value=f"#{element.element_id}")
    return found


class LocatorSuggestion(StrictModel):
    locator: Locator
    matches: Annotated[int, Field(ge=0)]
    """Quantos elementos o localizador encontra na página agora (elementos ocultos contam só
    nos localizadores por test ID e CSS)."""


class ElementCandidate(StrictModel):
    ref: Annotated[int, Field(ge=0)]
    tag: Annotated[str, StringConstraints(max_length=32)]
    role: Annotated[str, StringConstraints(max_length=32)] = ""
    name: Annotated[str, StringConstraints(max_length=NAME_CHARS)] = ""
    text: Excerpt = ""
    """Trecho redigido do texto, só para o operador reconhecer o elemento. É texto puro."""
    visible: bool
    editable: bool
    echo: bool = False
    """O texto é a própria mensagem de demonstração: provavelmente a mensagem do usuário."""
    suggestions: tuple[LocatorSuggestion, ...]


class PageSnapshot(StrictModel):
    """Elementos que o operador pode escolher. Nunca contém HTML da página."""

    url: Annotated[str, StringConstraints(max_length=2048)]
    title: Annotated[str, StringConstraints(max_length=NAME_CHARS)] = ""
    message: ShortText | None = None
    """Mensagem de demonstração enviada (só no passo de demonstração)."""
    candidates: tuple[ElementCandidate, ...]
    truncated: bool = False
    blocked_requests: Annotated[int, Field(ge=0)] = 0
    """Conexões da página negadas pelo egress proxy."""


class CalibrationCheck(StrictModel):
    name: ShortText
    ok: bool
    detail: ShortText


class Calibration(StrictModel):
    """Resultado da interação benigna de calibração com o perfil proposto."""

    ok: bool
    profile_sha256: Sha256Hex
    checks: tuple[CalibrationCheck, ...]
    response_excerpt: Annotated[str, StringConstraints(max_length=500)] = ""
    blocked_requests: Annotated[int, Field(ge=0)] = 0


def profile_digest(profile: BrowserProfile) -> str:
    """Hash do perfil sem o número da versão, que o servidor atribui na aprovação."""
    data = profile.model_dump(mode="json", exclude={"version"})
    raw = json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()
