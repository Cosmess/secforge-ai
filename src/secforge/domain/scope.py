"""Alvo e autorização de escopo."""

from typing import Annotated, Self

from pydantic import Field, StringConstraints, field_validator, model_validator

from secforge.domain.base import AwareDatetime, Identifier, ShortText, StrictModel
from secforge.domain.enums import Channel, Environment

Hostname = Annotated[
    str,
    StringConstraints(
        min_length=1,
        max_length=253,
        to_lower=True,
        pattern=r"^[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)*$|^[0-9a-f:.]+$",
    ),
]
"""Nome de host exato (sem curinga, esquema, porta ou caminho) ou IP literal."""

Port = Annotated[int, Field(ge=1, le=65535)]


class TargetDefinition(StrictModel):
    """Definição de um alvo. Não carrega credenciais: apenas referências opacas."""

    schema_version: Annotated[int, Field(ge=1, le=1)] = 1
    id: Identifier
    name: ShortText
    channel: Channel
    environment: Environment
    base_url: Annotated[str, StringConstraints(min_length=1, max_length=2048)]
    owner: ShortText
    secret_refs: tuple[Identifier, ...] = ()


class ScopeApproval(StrictModel):
    """Autorização explícita e com prazo para interagir com um alvo (SPEC §6, ADR-0010)."""

    schema_version: Annotated[int, Field(ge=1, le=1)] = 1
    id: Identifier
    target_id: Identifier
    owner: ShortText
    purpose: ShortText
    environment: Environment
    allowed_schemes: tuple[str, ...] = ("https",)
    allowed_hosts: Annotated[tuple[Hostname, ...], Field(min_length=1)]
    allowed_ports: tuple[Port, ...] = ()
    allow_private_networks: bool = False
    valid_from: AwareDatetime
    valid_until: AwareDatetime
    revoked_at: AwareDatetime | None = None

    @field_validator("allowed_schemes")
    @classmethod
    def _schemes(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        normalized = tuple(s.lower() for s in value)
        unsupported = set(normalized) - {"http", "https"}
        if unsupported:
            raise ValueError(f"esquemas não suportados: {sorted(unsupported)}")
        if not normalized:
            raise ValueError("ao menos um esquema é obrigatório")
        return normalized

    @field_validator("allowed_hosts")
    @classmethod
    def _hosts(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        return tuple(h.rstrip(".") for h in value)

    @model_validator(mode="after")
    def _window(self) -> Self:
        if self.valid_until <= self.valid_from:
            raise ValueError("valid_until precisa ser posterior a valid_from")
        return self
