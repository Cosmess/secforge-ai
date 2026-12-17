"""Base comum dos contratos de domínio.

Os contratos são estritos: campos desconhecidos são rejeitados, instâncias são imutáveis e
datas precisam ter fuso horário. Este módulo só depende da biblioteca padrão e do Pydantic.
"""

from datetime import datetime
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, StringConstraints


class StrictModel(BaseModel):
    """Modelo base: imutável, sem campos extras e com validação na atribuição."""

    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
        str_strip_whitespace=True,
        validate_default=True,
    )


def _require_tz(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("a data precisa ter fuso horário (ex.: 2026-12-15T10:00:00Z)")
    return value


AwareDatetime = Annotated[datetime, AfterValidator(_require_tz)]
"""Datetime obrigatoriamente com fuso horário."""

IDENTIFIER_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9._:-]*$"
Identifier = Annotated[
    str,
    StringConstraints(min_length=1, max_length=128, pattern=IDENTIFIER_PATTERN),
]
"""Identificador estável: letras, números, ponto, hífen, sublinhado e dois-pontos."""

ShortText = Annotated[str, StringConstraints(min_length=1, max_length=500)]
LongText = Annotated[str, StringConstraints(max_length=20_000)]
Sha256Hex = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]
