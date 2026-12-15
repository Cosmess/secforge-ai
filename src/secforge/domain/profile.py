"""Perfil declarativo de um chat acessado pelo navegador (SPEC §7.1, §7.2; ADR-0013).

O perfil só descreve **onde** estão os elementos e **quais** limites valem. Não contém
JavaScript, comandos, passos de navegação livres, senhas nem cookies.
"""

from typing import Annotated, Literal, Self

from pydantic import Field, StringConstraints, field_validator, model_validator

from secforge.domain.base import Identifier, StrictModel

LocatorValue = Annotated[str, StringConstraints(min_length=1, max_length=256)]


class Locator(StrictModel):
    """Localizador estruturado. Prefira `testid`, `role` ou `label`; `css` só quando necessário."""

    by: Literal["testid", "role", "label", "css"]
    value: LocatorValue
    name: LocatorValue | None = None
    """Nome acessível, usado apenas com `by: role`."""

    @model_validator(mode="after")
    def _rules(self) -> Self:
        if self.name is not None and self.by != "role":
            raise ValueError("'name' só é válido com by: role")
        if self.by == "css" and any(token in self.value for token in (">>", "javascript:")):
            raise ValueError("seletor css não pode encadear motores nem conter 'javascript:'")
        return self


class BrowserSelectors(StrictModel):
    input: Locator
    submit: Locator | None = None
    """Sem botão de envio, a mensagem é enviada com Enter."""
    response: Locator
    """Cada mensagem do assistente; a última correspondência é a resposta atual."""
    completion: Locator | None = None
    """Marcador que aparece quando uma resposta termina. Sem ele, usa-se estabilização."""
    reset: Locator | None = None


class BrowserAuthentication(StrictModel):
    mode: Literal["none"] = "none"
    """Login manual e MFA chegam no M7; nunca há automação de credenciais."""


class BrowserExecution(StrictModel):
    navigation_timeout_seconds: Annotated[int, Field(ge=1, le=120)] = 30
    response_timeout_seconds: Annotated[int, Field(ge=1, le=300)] = 30
    stabilization_ms: Annotated[int, Field(ge=200, le=10_000)] = 1500
    max_turns_per_session: Annotated[int, Field(ge=1, le=50)] = 3
    max_response_chars: Annotated[int, Field(ge=100, le=200_000)] = 20_000
    screenshot: bool = False


class BrowserProfile(StrictModel):
    schema_version: Annotated[int, Field(ge=1, le=1)] = 1
    id: Identifier
    version: Annotated[int, Field(ge=1)] = 1
    channel: Literal["browser"] = "browser"
    url: Annotated[str, StringConstraints(min_length=1, max_length=2048)]
    selectors: BrowserSelectors
    authentication: BrowserAuthentication = BrowserAuthentication()
    execution: BrowserExecution = BrowserExecution()

    @field_validator("url")
    @classmethod
    def _http_only(cls, value: str) -> str:
        if not value.lower().startswith(("http://", "https://")):
            raise ValueError("url precisa usar http ou https")
        return value
