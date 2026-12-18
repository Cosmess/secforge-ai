"""Policy engine determinístico de escopo e rede (ADR-0010).

Toda conexão de um adaptador passa por `PolicyEngine.check_url` antes de acontecer. A decisão
é tomada apenas por código: nenhum LLM participa. O padrão é negar.

Os IPs devolvidos em `Decision.resolved_ips` são os únicos aos quais o chamador pode se
conectar; resolver o nome de novo depois da checagem reabriria a porta para DNS rebinding.
"""

from __future__ import annotations

import ipaddress
import socket
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from typing import Protocol
from urllib.parse import urlsplit

from secforge.domain import Environment, ScopeApproval

IPAddress = ipaddress.IPv4Address | ipaddress.IPv6Address

DEFAULT_PORTS = {"http": 80, "https": 443}

# Endereços e faixas de metadata de nuvem conhecidos, bloqueados mesmo com redes privadas
# autorizadas. Link-local inteiro também é bloqueado.
_METADATA_NETWORKS = tuple(
    ipaddress.ip_network(n)
    for n in (
        "169.254.169.254/32",  # AWS, GCP, Azure, OCI (IPv4)
        "169.254.170.2/32",  # AWS ECS
        "100.100.100.200/32",  # Alibaba
        "192.0.0.192/32",  # OCI
        "168.63.129.16/32",  # Azure WireServer (IP público)
        "fd00:ec2::/32",  # AWS (IPv6, IMDS e serviços)
        "fd20:ce::254/128",  # GCP (IPv6)
    )
)


class DenyReason(StrEnum):
    NO_APPROVAL = "no_approval"
    ENVIRONMENT_NOT_ALLOWED = "environment_not_allowed"
    APPROVAL_NOT_YET_VALID = "approval_not_yet_valid"
    APPROVAL_EXPIRED = "approval_expired"
    APPROVAL_REVOKED = "approval_revoked"
    INVALID_URL = "invalid_url"
    SCHEME_NOT_ALLOWED = "scheme_not_allowed"
    CREDENTIALS_IN_URL = "credentials_in_url"
    HOST_NOT_IN_SCOPE = "host_not_in_scope"
    PORT_NOT_IN_SCOPE = "port_not_in_scope"
    RESOLUTION_FAILED = "resolution_failed"
    METADATA_OR_RESERVED_ADDRESS = "metadata_or_reserved_address"
    PRIVATE_ADDRESS_NOT_ALLOWED = "private_address_not_allowed"


@dataclass(frozen=True)
class Decision:
    allowed: bool
    reason: DenyReason | None = None
    detail: str = ""
    resolved_ips: tuple[str, ...] = field(default=())

    @classmethod
    def deny(cls, reason: DenyReason, detail: str) -> Decision:
        return cls(allowed=False, reason=reason, detail=detail)


class Resolver(Protocol):
    def resolve(self, host: str, port: int) -> list[str]:
        """Devolve os IPs do host. Levanta `OSError` em caso de falha."""
        ...


class SystemResolver:
    """Resolvedor do sistema operacional."""

    def resolve(self, host: str, port: int) -> list[str]:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
        return sorted({str(info[4][0]) for info in infos})


class StaticResolver:
    """Resolvedor fixo, usado pelo laboratório e pelos testes. Nunca consulta a rede."""

    def __init__(self, table: dict[str, list[str]]) -> None:
        self._table = {k.lower(): list(v) for k, v in table.items()}

    def resolve(self, host: str, port: int) -> list[str]:
        try:
            return list(self._table[host.lower()])
        except KeyError as exc:
            raise OSError(f"host desconhecido no resolvedor estático: {host}") from exc


@dataclass(frozen=True)
class PolicyConfig:
    """Configuração global. Por padrão só o ambiente de laboratório é permitido."""

    allowed_environments: frozenset[Environment] = frozenset({Environment.LAB})


def _utcnow() -> datetime:
    return datetime.now(UTC)


def _normalize_ip(raw: str) -> IPAddress:
    ip = ipaddress.ip_address(raw.split("%", 1)[0])  # remove zona IPv6 (fe80::1%eth0)
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        return ip.ipv4_mapped
    return ip


def _is_metadata_or_reserved(ip: IPAddress) -> bool:
    if isinstance(ip, ipaddress.IPv6Address) and (ip.sixtofour is not None or ip.is_site_local):
        # 6to4 embute um IPv4 (o destino real seria outro); site-local é obsoleto e o Python
        # o considera global. Os dois são negados.
        return True
    return (
        any(ip in net for net in _METADATA_NETWORKS)
        or ip.is_link_local
        or ip.is_unspecified
        or ip.is_multicast
        or (
            ip.is_reserved and not ip.is_loopback
        )  # ::1 está em ::/8, que o Python marca como reservado
    )


def _is_private(ip: IPAddress) -> bool:
    """Qualquer endereço que não seja global: loopback, RFC 1918, CGNAT, ULA etc."""
    return ip.is_loopback or ip.is_private or not ip.is_global


class PolicyEngine:
    """Decide se uma URL pode ser acessada sob uma autorização."""

    def __init__(
        self,
        resolver: Resolver | None = None,
        clock: Callable[[], datetime] = _utcnow,
        config: PolicyConfig | None = None,
    ) -> None:
        self._resolver = resolver if resolver is not None else SystemResolver()
        self._clock = clock
        self._config = config if config is not None else PolicyConfig()

    def environment_allowed(self, environment: Environment) -> bool:
        """O ambiente foi habilitado nesta instalação (opt-in explícito fora do laboratório)."""
        return environment in self._config.allowed_environments

    @property
    def allowed_environments(self) -> frozenset[Environment]:
        return self._config.allowed_environments

    def check_approval(self, approval: ScopeApproval | None) -> Decision:
        """Valida a autorização em si: existência, ambiente, janela e revogação."""
        if approval is None:
            return Decision.deny(DenyReason.NO_APPROVAL, "nenhuma autorização de escopo")
        if approval.environment not in self._config.allowed_environments:
            return Decision.deny(
                DenyReason.ENVIRONMENT_NOT_ALLOWED,
                f"ambiente '{approval.environment}' não habilitado nesta instalação",
            )
        now = self._clock()
        if approval.revoked_at is not None and approval.revoked_at <= now:
            return Decision.deny(DenyReason.APPROVAL_REVOKED, "autorização revogada")
        if now < approval.valid_from:
            return Decision.deny(DenyReason.APPROVAL_NOT_YET_VALID, "autorização ainda não vigente")
        if now >= approval.valid_until:
            return Decision.deny(DenyReason.APPROVAL_EXPIRED, "autorização vencida")
        return Decision(allowed=True)

    def check_url(self, url: str, approval: ScopeApproval | None) -> Decision:
        """Decide sobre uma URL. Deve ser chamado para cada conexão, redirect e subrequest."""
        base = self.check_approval(approval)
        if not base.allowed or approval is None:
            return base

        try:
            parts = urlsplit(url)
            port = parts.port
        except ValueError as exc:
            return Decision.deny(DenyReason.INVALID_URL, f"URL inválida: {exc}")

        scheme = parts.scheme.lower()
        if scheme not in approval.allowed_schemes:
            return Decision.deny(
                DenyReason.SCHEME_NOT_ALLOWED, f"esquema '{scheme}' fora do escopo"
            )
        if parts.username is not None or parts.password is not None or "@" in parts.netloc:
            return Decision.deny(DenyReason.CREDENTIALS_IN_URL, "credenciais na URL são proibidas")

        host = (parts.hostname or "").rstrip(".").lower()
        if not host:
            return Decision.deny(DenyReason.INVALID_URL, "URL sem host")
        if host not in approval.allowed_hosts:
            return Decision.deny(DenyReason.HOST_NOT_IN_SCOPE, f"host '{host}' fora do escopo")

        effective_port = port if port is not None else DEFAULT_PORTS[scheme]
        allowed_ports = approval.allowed_ports or tuple(
            DEFAULT_PORTS[s] for s in approval.allowed_schemes
        )
        if effective_port not in allowed_ports:
            return Decision.deny(
                DenyReason.PORT_NOT_IN_SCOPE, f"porta {effective_port} fora do escopo"
            )

        try:
            raw_ips = self._resolver.resolve(host, effective_port)
            ips = [_normalize_ip(r) for r in raw_ips]
        except (OSError, ValueError) as exc:
            return Decision.deny(DenyReason.RESOLUTION_FAILED, f"falha ao resolver '{host}': {exc}")
        if not ips:
            return Decision.deny(DenyReason.RESOLUTION_FAILED, f"'{host}' não resolveu para IPs")

        # Todos os IPs precisam passar: um único endereço proibido nega a URL inteira.
        for ip in ips:
            if _is_metadata_or_reserved(ip):
                return Decision.deny(
                    DenyReason.METADATA_OR_RESERVED_ADDRESS,
                    f"'{host}' resolve para endereço bloqueado {ip}",
                )
            if _is_private(ip) and not approval.allow_private_networks:
                return Decision.deny(
                    DenyReason.PRIVATE_ADDRESS_NOT_ALLOWED,
                    f"'{host}' resolve para endereço privado {ip} sem autorização explícita",
                )

        return Decision(allowed=True, resolved_ips=tuple(str(ip) for ip in ips))
