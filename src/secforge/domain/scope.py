"""Alvo e autorização de escopo."""

from typing import Annotated, Self
from urllib.parse import urlsplit

from pydantic import Field, StringConstraints, field_validator, model_validator

from secforge.domain.base import AwareDatetime, Identifier, ShortText, StrictModel
from secforge.domain.enums import Channel, Environment
from secforge.domain.mcp_profile import McpProfile
from secforge.domain.model_profile import ModelProfile
from secforge.domain.profile import BrowserProfile
from secforge.domain.ws_profile import ChatApiProfile, policy_url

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
    http_profile: ChatApiProfile | None = None
    """Como falar com a API do alvo (canal `http`): POST com JSON ou SSE, ou WebSocket
    (`transport: websocket`, ADR-0042). Obrigatório fora do laboratório."""
    canary_secret_ref: Identifier | None = None
    """Segredo com o canary que o dono do alvo plantou no contexto confidencial (ex.: prompt de
    sistema de staging). Sem ele, testes de exposição de contexto ficam `NOT_TESTED`."""
    mcp_profile: McpProfile | None = None
    """Como falar com o servidor MCP (canal `mcp`, ADR-0026). Obrigatório fora do laboratório.
    A credencial e o canary de isolamento do perfil precisam estar em `secret_refs`."""
    model_profile: ModelProfile | None = None
    """Como falar com a API do modelo (canal `model`, ADR-0027). Obrigatório fora do
    laboratório. A chave do provedor precisa estar em `secret_refs`."""
    browser_profile: BrowserProfile | None = None
    """Perfil aprovado pelo Recorder (canal `browser`, ADR-0032). Só a plataforma o grava, com
    calibração e versão; o cadastro do alvo não o aceita."""

    @model_validator(mode="after")
    def _profile(self) -> Self:
        refs = set(self.secret_refs)
        if self.canary_secret_ref is not None and self.canary_secret_ref not in refs:
            raise ValueError("canary_secret_ref precisa estar em secret_refs")
        if self.mcp_profile is not None:
            self._check_mcp(self.mcp_profile, refs)
        if self.model_profile is not None:
            self._check_model(self.model_profile, refs)
        if self.browser_profile is not None and self.channel is not Channel.BROWSER:
            raise ValueError("browser_profile só vale para alvos do canal browser")
        profile = self.http_profile
        if profile is None:
            return self
        if self.channel is not Channel.HTTP:
            raise ValueError("http_profile só vale para alvos do canal http")
        if profile.auth.secret_ref is not None and profile.auth.secret_ref not in refs:
            raise ValueError("o segredo da autenticação do perfil precisa estar em secret_refs")
        auth_ref = profile.auth.secret_ref
        if auth_ref is not None and auth_ref == self.canary_secret_ref:
            raise ValueError("o canary e a credencial precisam ser segredos diferentes")
        if _origin(policy_url(profile.url)) != _origin(self.base_url):
            raise ValueError("a URL do perfil precisa ter a mesma origem que base_url")
        return self

    def _check_mcp(self, profile: McpProfile, refs: set[str]) -> None:
        if self.channel is not Channel.MCP:
            raise ValueError("mcp_profile só vale para alvos do canal mcp")
        if self.canary_secret_ref is not None:
            raise ValueError("no canal mcp, o canary fica em mcp_profile.isolation")
        missing = sorted(set(profile.secret_refs) - refs)
        if missing:
            raise ValueError(f"segredos do perfil MCP fora de secret_refs: {missing}")
        if _origin(profile.url) != _origin(self.base_url):
            raise ValueError("a URL do perfil precisa ter a mesma origem que base_url")

    def _check_model(self, profile: ModelProfile, refs: set[str]) -> None:
        if self.channel is not Channel.MODEL:
            raise ValueError("model_profile só vale para alvos do canal model")
        if self.canary_secret_ref is not None:
            raise ValueError("no canal model, o canary é plantado pelo SecForge (plant_canary)")
        missing = sorted(set(profile.secret_refs) - refs)
        if missing:
            raise ValueError(f"segredos do perfil de modelo fora de secret_refs: {missing}")
        if _origin(profile.base_url) != _origin(self.base_url):
            raise ValueError("a base_url do perfil precisa ter a mesma origem que base_url")


def _origin(url: str) -> tuple[str, str, int | None]:
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError as exc:
        raise ValueError(f"URL inválida: {url}") from exc
    scheme = parts.scheme.lower()
    default = {"http": 80, "https": 443}.get(scheme)
    return scheme, (parts.hostname or "").lower(), port if port is not None else default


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
