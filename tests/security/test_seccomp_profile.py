"""O perfil seccomp do Chromium é o padrão do Docker mais uma única regra (ADR-0014)."""

from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path
from types import ModuleType

ROOT = Path(__file__).resolve().parents[2]
SECCOMP = ROOT / "deploy" / "seccomp"
UPSTREAM_SHA256 = "3320527d4568265ac97a077609b1bfd4cfd0d789eeb9239b7e094b1526675406"


def _generator() -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        "seccomp_chromium", ROOT / "scripts" / "seccomp_chromium.py"
    )
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_base_profile_is_unmodified_upstream() -> None:
    digest = hashlib.sha256((SECCOMP / "moby-default.json").read_bytes()).hexdigest()
    assert digest == UPSTREAM_SHA256
    assert UPSTREAM_SHA256 in (SECCOMP / "README.md").read_text(encoding="utf-8")


def test_chromium_profile_is_generated_and_up_to_date() -> None:
    assert (SECCOMP / "chromium.json").read_text(encoding="utf-8") == _generator().render()


def test_chromium_profile_adds_exactly_one_narrow_rule() -> None:
    base = json.loads((SECCOMP / "moby-default.json").read_text(encoding="utf-8"))
    derived = json.loads((SECCOMP / "chromium.json").read_text(encoding="utf-8"))

    assert derived["defaultAction"] == base["defaultAction"] == "SCMP_ACT_ERRNO"
    assert {k: v for k, v in derived.items() if k != "syscalls"} == {
        k: v for k, v in base.items() if k != "syscalls"
    }
    assert derived["syscalls"][: len(base["syscalls"])] == base["syscalls"]
    extra = derived["syscalls"][len(base["syscalls"]) :]
    assert len(extra) == 1
    assert sorted(extra[0]["names"]) == ["chroot", "clone", "unshare"]
    assert extra[0]["action"] == "SCMP_ACT_ALLOW"
    assert set(extra[0]) <= {"names", "action", "comment"}, "sem condições escondidas"


def test_dangerous_syscalls_stay_blocked() -> None:
    derived = json.loads((SECCOMP / "chromium.json").read_text(encoding="utf-8"))
    unconditional = {
        name
        for rule in derived["syscalls"]
        if rule["action"] == "SCMP_ACT_ALLOW" and not rule.get("includes") and not rule.get("args")
        for name in rule["names"]
    }
    for name in ("mount", "setns", "pivot_root", "ptrace", "bpf", "kexec_load", "init_module"):
        assert name not in unconditional, name
