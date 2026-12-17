"""Escopo, autorização e política de rede."""

from secforge.scope.policy import (
    DEFAULT_PORTS,
    Decision,
    DenyReason,
    PolicyConfig,
    PolicyEngine,
    Resolver,
    StaticResolver,
    SystemResolver,
)

__all__ = [
    "DEFAULT_PORTS",
    "Decision",
    "DenyReason",
    "PolicyConfig",
    "PolicyEngine",
    "Resolver",
    "StaticResolver",
    "SystemResolver",
]
