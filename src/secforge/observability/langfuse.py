"""Traces opcionais para o Langfuse por OTLP/HTTP JSON (ADR-0038).

O Langfuse recebe traces OpenTelemetry em `POST /api/public/otel/v1/traces`, com
`Authorization: Bearer <chave secreta>`, `langfuse-project-id` e
`x-langfuse-ingestion-version: 4` (documentação do Langfuse, conferida em 2026-12-18; a API
antiga `POST /api/public/ingestion` foi aposentada no Langfuse Cloud em 2026-11-16).

Só metadados saem, a partir de `CallRecord`, que não tem campo de texto: tipo de chamada,
provedor, modelo, tempos, tokens, estado, validade da saída, rótulo (lista fechada) e ID do teste
do catálogo. O envio passa pelo `PolicyHttpClient`, com autorização só para o host do Langfuse.
Falha na exportação nunca falha o trabalho: vira um aviso.
"""

from __future__ import annotations

import json
import secrets
from collections.abc import Sequence
from datetime import datetime
from typing import Any

from secforge import __version__
from secforge.adapters.base import ScopeDeniedError
from secforge.adapters.http.client import HttpTransportError, PolicyHttpClient
from secforge.adapters.model.adapter import SecretResolver
from secforge.assessment.judge import CallRecord, judge_engine, service_approval
from secforge.domain.judge import LangfuseConfig
from secforge.scope import PolicyEngine

INGESTION_VERSION = "4"
SPAN_KIND_INTERNAL = 1
SPAN_KIND_CLIENT = 3
STATUS_OK = 1
STATUS_ERROR = 2


def _nanos(at: datetime) -> str:
    return str(int(at.timestamp() * 1_000_000_000))


def _attr(key: str, value: str | int | bool) -> dict[str, Any]:
    if isinstance(value, bool):
        return {"key": key, "value": {"boolValue": value}}
    if isinstance(value, int):
        return {"key": key, "value": {"intValue": str(value)}}
    return {"key": key, "value": {"stringValue": value}}


def _call_span(record: CallRecord, trace_id: str, parent_id: str) -> dict[str, Any]:
    attrs = [
        _attr("langfuse.observation.model.name", record.model),
        _attr("gen_ai.request.model", record.model),
        _attr("secforge.provider", record.provider),
        _attr("secforge.status", record.status),
        _attr("secforge.output_valid", record.output_valid),
    ]
    if record.input_tokens is not None:
        attrs.append(_attr("gen_ai.usage.input_tokens", record.input_tokens))
    if record.output_tokens is not None:
        attrs.append(_attr("gen_ai.usage.output_tokens", record.output_tokens))
    if record.label is not None:
        attrs.append(_attr("secforge.label", record.label))
    if record.test_id is not None:
        attrs.append(_attr("secforge.test_id", record.test_id))
    return {
        "traceId": trace_id,
        "spanId": secrets.token_hex(8),
        "parentSpanId": parent_id,
        "name": record.kind,
        "kind": SPAN_KIND_CLIENT,
        "startTimeUnixNano": _nanos(record.started_at),
        "endTimeUnixNano": _nanos(record.finished_at),
        "attributes": attrs,
        "status": {"code": STATUS_OK if record.status == "ok" else STATUS_ERROR},
    }


def otlp_payload(
    job: str,
    records: Sequence[CallRecord],
    *,
    prompt_version: str,
    started_at: datetime,
    finished_at: datetime,
) -> dict[str, Any]:
    """Um trace por trabalho (calibração, revisão ou rascunho), com um span por chamada."""
    trace_id = secrets.token_hex(16)
    root_id = secrets.token_hex(8)
    root = {
        "traceId": trace_id,
        "spanId": root_id,
        "name": f"secforge.{job}",
        "kind": SPAN_KIND_INTERNAL,
        "startTimeUnixNano": _nanos(started_at),
        "endTimeUnixNano": _nanos(max(finished_at, started_at)),
        "attributes": [
            _attr("langfuse.trace.name", f"secforge.{job}"),
            _attr("langfuse.trace.metadata.prompt_version", prompt_version),
            _attr("langfuse.trace.metadata.secforge_version", __version__),
            _attr("langfuse.trace.metadata.calls", len(records)),
        ],
        "status": {"code": STATUS_OK},
    }
    spans = [root, *(_call_span(r, trace_id, root_id) for r in records)]
    return {
        "resourceSpans": [
            {
                "resource": {
                    "attributes": [
                        _attr("service.name", "secforge-ai"),
                        _attr("service.version", __version__),
                    ]
                },
                "scopeSpans": [
                    {
                        "scope": {"name": "secforge.assistance", "version": __version__},
                        "spans": spans,
                    }
                ],
            }
        ]
    }


class LangfuseExporter:
    """Envia um trace ao Langfuse. Devolve `None` ou o motivo da falha (aviso, nunca erro)."""

    def __init__(
        self,
        config: LangfuseConfig,
        *,
        resolve_secret: SecretResolver,
        engine: PolicyEngine | None = None,
        now: datetime,
    ) -> None:
        self.config = config
        self._resolve_secret = resolve_secret
        self._engine = engine if engine is not None else judge_engine()
        self._approval = service_approval(
            config.base_url,
            allow_private=config.allow_private_network,
            now=now,
            purpose="Traces opcionais no Langfuse (ADR-0038)",
        )

    async def export(
        self,
        job: str,
        records: Sequence[CallRecord],
        *,
        prompt_version: str,
        started_at: datetime,
        finished_at: datetime,
    ) -> str | None:
        try:
            key = self._resolve_secret(self.config.secret_key_ref)
        except Exception:
            return f"Langfuse: segredo '{self.config.secret_key_ref}' indisponível"
        body = json.dumps(
            otlp_payload(
                job,
                records,
                prompt_version=prompt_version,
                started_at=started_at,
                finished_at=finished_at,
            )
        ).encode("utf-8")
        headers = [
            ("Content-Type", "application/json"),
            ("Authorization", f"Bearer {key}"),
            ("langfuse-project-id", self.config.project_id),
            ("x-langfuse-ingestion-version", INGESTION_VERSION),
        ]
        client = PolicyHttpClient(self._engine, self._approval)
        try:
            response = await client.request(
                "POST",
                self.config.traces_url,
                headers=headers,
                body=body,
                sensitive_headers=("Authorization",),
                max_redirects=0,
                max_bytes=64 * 1024,
                timeout=float(self.config.timeout_seconds),
            )
        except ScopeDeniedError as exc:
            return f"Langfuse: escopo negado ({exc.reason})"
        except HttpTransportError as exc:
            return f"Langfuse: falha de transporte ({exc.status})"
        if not 200 <= response.status < 300:
            return f"Langfuse: HTTP {response.status}"
        return None
