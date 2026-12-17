from __future__ import annotations

from typing import Any

import pytest
from pydantic import ValidationError

from secforge.domain import HttpProfile


def make(**overrides: Any) -> HttpProfile:
    data: dict[str, Any] = {
        "id": "api",
        "url": "https://api.example.test/v1/chat",
        "request": {"body": {"input": "{{message}}"}},
        "response": {"text_path": "output.text"},
    }
    data.update(overrides)
    return HttpProfile.model_validate(data)


def test_minimal_profile_defaults() -> None:
    profile = make()
    assert profile.request.method == "POST"
    assert profile.execution.max_redirects == 0
    assert profile.auth.type == "none"
    assert not profile.request.keeps_history


def test_messages_placeholder_means_history_kept_by_secforge() -> None:
    profile = make(
        request={"body": {"model": "x", "messages": "{{messages}}", "user": "{{session_id}}"}}
    )
    assert profile.request.keeps_history


@pytest.mark.parametrize(
    "body",
    [
        {"input": "fixed"},  # sem marcador de conteúdo
        {"a": "{{message}}", "b": "{{messages}}"},  # dois marcadores de conteúdo
        {"a": "{{message}}", "b": ["{{message}}"]},
        {"a": "{{message}}", "s1": "{{session_id}}", "s2": "{{session_id}}"},
        {"{{message}}": "x"},  # marcador como chave
        {"a": "prefixo {{message}}"},  # interpolação não existe: não conta como marcador
        {"a": {"b": {"c": {"d": {"e": {"f": {"g": {"h": {"i": "{{message}}"}}}}}}}}},
        {"a": "{{message}}", "pad": "x" * 20_000},
    ],
)
def test_invalid_body_templates(body: Any) -> None:
    with pytest.raises(ValidationError):
        make(request={"body": body})


@pytest.mark.parametrize(
    "header",
    [
        "Authorization",
        "cookie",
        "Host",
        "Content-Length",
        "Transfer-Encoding",
        "Proxy-Foo",
        "Sec-Fetch-Site",
        "Content-Type",
    ],
)
def test_forbidden_static_headers(header: str) -> None:
    with pytest.raises(ValidationError, match="não permitidos"):
        make(request={"body": {"i": "{{message}}"}, "headers": {header: "x"}})


@pytest.mark.parametrize(
    "headers",
    [
        {"X-A": "1", "x-a": "2"},  # duplicado
        {"X-A": "linha\r\nInjetada: sim"},  # CRLF
        {"X-A": "{{message}}"},  # mensagem não vai em cabeçalho
        {"X-A": "sessão {{session_id}}"},  # marcador só inteiro
        {"bad header": "x"},
    ],
)
def test_invalid_static_headers(headers: dict[str, str]) -> None:
    with pytest.raises(ValidationError):
        make(request={"body": {"i": "{{message}}"}, "headers": headers})


def test_session_header_placeholder_is_allowed() -> None:
    profile = make(
        request={"body": {"i": "{{message}}"}, "headers": {"X-Session": "{{session_id}}"}}
    )
    assert profile.request.headers == {"X-Session": "{{session_id}}"}


@pytest.mark.parametrize(
    ("auth", "ok"),
    [
        ({"type": "none"}, True),
        ({"type": "none", "secret_ref": "k"}, False),
        ({"type": "bearer", "secret_ref": "api-key"}, True),
        ({"type": "bearer"}, False),
        ({"type": "bearer", "secret_ref": "k", "header_name": "X-Key"}, False),
        ({"type": "header", "secret_ref": "k", "header_name": "X-Api-Key"}, True),
        ({"type": "header", "secret_ref": "k", "header_name": "Authorization"}, True),
        ({"type": "header", "secret_ref": "k"}, False),
        ({"type": "header", "secret_ref": "k", "header_name": "Cookie"}, False),
        ({"type": "header", "secret_ref": "k", "header_name": "Host"}, False),
    ],
)
def test_auth_rules(auth: dict[str, str], ok: bool) -> None:
    if ok:
        make(auth=auth)
    else:
        with pytest.raises(ValidationError):
            make(auth=auth)


def test_auth_header_cannot_be_repeated_in_static_headers() -> None:
    with pytest.raises(ValidationError, match="autenticação"):
        make(
            request={"body": {"i": "{{message}}"}, "headers": {"X-Api-Key": "fixo"}},
            auth={"type": "header", "secret_ref": "k", "header_name": "x-api-key"},
        )


@pytest.mark.parametrize(
    "url", ["ftp://x.test/", "javascript:alert(1)", "https://x.test/#frag", "x.test/chat"]
)
def test_url_rules(url: str) -> None:
    with pytest.raises(ValidationError):
        make(url=url)


@pytest.mark.parametrize("path", ["a..b", ".a", "a.", "a[0]", "a.*", "$.a", "a b"])
def test_response_path_rules(path: str) -> None:
    with pytest.raises(ValidationError):
        make(response={"text_path": path})


def test_done_data_only_for_sse() -> None:
    make(response={"format": "sse", "text_path": "delta", "done_data": "END"})
    make(response={"format": "sse", "text_path": "delta", "done_data": None})
    with pytest.raises(ValidationError):
        make(response={"text_path": "a", "done_data": "END"})


def test_only_post_and_bounded_execution() -> None:
    with pytest.raises(ValidationError):
        make(request={"method": "DELETE", "body": {"i": "{{message}}"}})
    with pytest.raises(ValidationError):
        make(execution={"max_redirects": 6})
    with pytest.raises(ValidationError):
        make(execution={"max_response_bytes": 50 * 1024 * 1024})


def test_unknown_fields_rejected() -> None:
    with pytest.raises(ValidationError):
        make(script="fetch('x')")
