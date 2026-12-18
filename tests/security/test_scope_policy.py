"""Testes de abuso do policy engine (threat model T-01, T-02)."""

from __future__ import annotations

from datetime import datetime, timedelta

import pytest

from secforge.domain import Environment, ScopeApproval
from secforge.scope import DenyReason, PolicyConfig, PolicyEngine, StaticResolver
from tests.conftest import NOW, PUBLIC_IP, make_approval


def engine(
    table: dict[str, list[str]] | None = None,
    at: datetime = NOW,
    environments: frozenset[Environment] | None = None,
) -> PolicyEngine:
    resolver = StaticResolver(table if table is not None else {"app.example.test": [PUBLIC_IP]})
    config = PolicyConfig(environments) if environments is not None else PolicyConfig()
    return PolicyEngine(resolver=resolver, clock=lambda: at, config=config)


def test_allows_in_scope_url_and_returns_pinned_ips(approval: ScopeApproval) -> None:
    decision = engine().check_url("https://app.example.test/chat", approval)
    assert decision.allowed
    assert decision.reason is None
    assert decision.resolved_ips == (PUBLIC_IP,)


def test_denies_without_approval() -> None:
    assert engine().check_url("https://app.example.test/", None).reason is DenyReason.NO_APPROVAL


@pytest.mark.parametrize(
    ("url", "reason"),
    [
        ("https://other.example.test/", DenyReason.HOST_NOT_IN_SCOPE),
        ("https://app.example.test.evil.test/", DenyReason.HOST_NOT_IN_SCOPE),
        ("https://sub.app.example.test/", DenyReason.HOST_NOT_IN_SCOPE),
        ("http://app.example.test/", DenyReason.SCHEME_NOT_ALLOWED),
        ("file:///etc/passwd", DenyReason.SCHEME_NOT_ALLOWED),
        ("javascript:alert(1)", DenyReason.SCHEME_NOT_ALLOWED),
        ("gopher://app.example.test/", DenyReason.SCHEME_NOT_ALLOWED),
        ("https://app.example.test:8443/", DenyReason.PORT_NOT_IN_SCOPE),
        ("https://user:pw@app.example.test/", DenyReason.CREDENTIALS_IN_URL),
        ("https://app.example.test@evil.test/", DenyReason.CREDENTIALS_IN_URL),
        ("https://app.example.test:99999/", DenyReason.INVALID_URL),
        ("https:///no-host", DenyReason.INVALID_URL),
    ],
)
def test_denies_out_of_scope_urls(approval: ScopeApproval, url: str, reason: DenyReason) -> None:
    decision = engine().check_url(url, approval)
    assert not decision.allowed
    assert decision.reason is reason


def test_host_match_is_case_insensitive_and_ignores_trailing_dot(approval: ScopeApproval) -> None:
    assert engine().check_url("https://APP.Example.TEST./x", approval).allowed


@pytest.mark.parametrize(
    "ip",
    [
        "169.254.169.254",  # metadata AWS/GCP/Azure
        "169.254.170.2",  # metadata ECS
        "100.100.100.200",  # metadata Alibaba
        "fd00:ec2::254",  # metadata AWS IPv6
        "169.254.1.1",  # link-local
        "fe80::1",  # link-local IPv6
        "0.0.0.0",  # noqa: S104 - não especificado
        "224.0.0.1",  # multicast
        "::ffff:169.254.169.254",  # metadata via IPv4 mapeado
        # Revisão do M7d (F4, F6):
        "fd00:ec2::23",  # faixa IPv6 de serviços da AWS
        "fd20:ce::254",  # metadata GCP IPv6
        "192.0.0.192",  # metadata OCI
        "168.63.129.16",  # Azure WireServer (IP público)
        "fec0::1",  # site-local obsoleto, que o Python considera global
        "2002:808:808::1",  # 6to4: embute 8.8.8.8, destino diferente do resolvido
    ],
)
def test_metadata_and_reserved_are_always_denied(ip: str) -> None:
    approval = make_approval(allow_private_networks=True)
    decision = engine({"app.example.test": [ip]}).check_url("https://app.example.test/", approval)
    assert decision.reason is DenyReason.METADATA_OR_RESERVED_ADDRESS


@pytest.mark.parametrize(
    "ip",
    [
        "127.0.0.1",
        "10.0.0.5",
        "172.16.3.4",
        "192.168.1.10",
        "100.64.0.1",  # CGNAT
        "::1",
        "fd12:3456::1",  # ULA
        "::ffff:127.0.0.1",  # loopback via IPv4 mapeado
        "::ffff:10.0.0.1",
    ],
)
def test_private_addresses_need_explicit_permission(ip: str) -> None:
    table = {"app.example.test": [ip]}
    denied = engine(table).check_url("https://app.example.test/", make_approval())
    assert denied.reason is DenyReason.PRIVATE_ADDRESS_NOT_ALLOWED

    allowed = engine(table).check_url(
        "https://app.example.test/", make_approval(allow_private_networks=True)
    )
    assert allowed.allowed


def test_dns_rebinding_any_forbidden_ip_denies_whole_url(approval: ScopeApproval) -> None:
    table = {"app.example.test": [PUBLIC_IP, "127.0.0.1"]}
    decision = engine(table).check_url("https://app.example.test/", approval)
    assert decision.reason is DenyReason.PRIVATE_ADDRESS_NOT_ALLOWED


def test_resolution_failure_is_denied(approval: ScopeApproval) -> None:
    decision = engine({}).check_url("https://app.example.test/", approval)
    assert decision.reason is DenyReason.RESOLUTION_FAILED


def test_empty_resolution_is_denied(approval: ScopeApproval) -> None:
    decision = engine({"app.example.test": []}).check_url("https://app.example.test/", approval)
    assert decision.reason is DenyReason.RESOLUTION_FAILED


def test_ip_literal_host_must_be_explicitly_in_scope(approval: ScopeApproval) -> None:
    table = {"127.0.0.1": ["127.0.0.1"], "2130706433": ["127.0.0.1"]}
    for url in ("https://127.0.0.1/", "https://2130706433/", "https://[::1]/"):
        assert engine(table).check_url(url, approval).reason is DenyReason.HOST_NOT_IN_SCOPE


def test_each_redirect_hop_is_checked_independently(approval: ScopeApproval) -> None:
    hops = ["https://app.example.test/login", "https://evil.test/steal"]
    decisions = [engine().check_url(h, approval) for h in hops]
    assert decisions[0].allowed
    assert decisions[1].reason is DenyReason.HOST_NOT_IN_SCOPE


@pytest.mark.parametrize(
    ("offset", "reason"),
    [
        (timedelta(hours=-2), DenyReason.APPROVAL_NOT_YET_VALID),
        (timedelta(hours=1), DenyReason.APPROVAL_EXPIRED),
        (timedelta(hours=5), DenyReason.APPROVAL_EXPIRED),
    ],
)
def test_approval_window_is_enforced(
    approval: ScopeApproval, offset: timedelta, reason: DenyReason
) -> None:
    decision = engine(at=NOW + offset).check_url("https://app.example.test/", approval)
    assert decision.reason is reason


def test_revoked_approval_is_denied() -> None:
    approval = make_approval(revoked_at=NOW - timedelta(minutes=1))
    assert engine().check_url("https://app.example.test/", approval).reason is (
        DenyReason.APPROVAL_REVOKED
    )


def test_future_revocation_does_not_deny_yet() -> None:
    approval = make_approval(revoked_at=NOW + timedelta(minutes=5))
    assert engine().check_url("https://app.example.test/", approval).allowed


@pytest.mark.parametrize("env", [Environment.STAGING, Environment.PRODUCTION])
def test_non_lab_environments_are_denied_by_default(env: Environment) -> None:
    approval = make_approval(environment=env)
    decision = engine().check_url("https://app.example.test/", approval)
    assert decision.reason is DenyReason.ENVIRONMENT_NOT_ALLOWED


def test_non_lab_environment_allowed_only_when_installation_enables_it() -> None:
    approval = make_approval(environment=Environment.STAGING)
    enabled = engine(environments=frozenset({Environment.LAB, Environment.STAGING}))
    assert enabled.check_url("https://app.example.test/", approval).allowed


def test_explicit_ports_override_scheme_defaults() -> None:
    approval = make_approval(allowed_ports=(8443,))
    assert engine().check_url("https://app.example.test:8443/", approval).allowed
    assert engine().check_url("https://app.example.test/", approval).reason is (
        DenyReason.PORT_NOT_IN_SCOPE
    )
