"""Escopo, autorização e política de rede."""

from secforge.scope.policy import (
    Decision,
    DenyReason,
    PolicyConfig,
    PolicyEngine,
    Resolver,
    StaticResolver,
    SystemResolver,
)

__all__ = [
    "Decision",
    "DenyReason",
    "PolicyConfig",
    "PolicyEngine",
    "Resolver",
    "StaticResolver",
    "SystemResolver",
]
