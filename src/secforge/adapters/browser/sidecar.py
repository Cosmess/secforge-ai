"""Browser em sidecar do modo endurecido (ADR-0033).

No modo padrão o Chromium roda no mesmo contêiner (ou processo) da aplicação, com todo o
tráfego mandado para o `EgressProxy` em 127.0.0.1. Um navegador comprometido ainda teria a
rede do contêiner. No modo endurecido:

- o Chromium roda em outro contêiner, numa rede Docker interna (sem rota para fora) em que o
  único vizinho é a aplicação;
- quem decide as opções de lançamento é o sidecar: sandbox ligado, sem resolução de nomes
  local e um proxy padrão que não leva a lugar nenhum. O cliente só conecta e abre contextos;
- cada contexto aponta para o `EgressProxy` da aplicação, no endereço dela na rede interna,
  com credencial aleatória por sessão. O proxy continua aplicando o policy engine.

`--host-resolver-rules` faz qualquer nome, e até IP literal, falhar na resolução. A exceção é
o nome da aplicação, que o sidecar libera (`--allow-proxy-host`) e a aplicação usa para
anunciar o proxy (`SECFORGE_BROWSER_PROXY_NAME`). Assim o proxy é encontrado pelo DNS da rede
interna mesmo que o IP da aplicação mude num reinício.

Lado da aplicação: `BrowserRuntime.from_env()` lê `SECFORGE_BROWSER_ENDPOINT` e
`SECFORGE_BROWSER_PROXY_NAME`. Lado do sidecar: `secforge-ai browser-server` (`serve_browser`)
sobe o servidor do Playwright com essas opções.
"""

from __future__ import annotations

import json
import os
import re
import signal
import socket
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING
from urllib.parse import urlsplit

if TYPE_CHECKING:
    from playwright.async_api import ProxySettings

    from secforge.adapters.browser.egress import EgressProxy

ENDPOINT_ENV = "SECFORGE_BROWSER_ENDPOINT"
PROXY_NAME_ENV = "SECFORGE_BROWSER_PROXY_NAME"
HOST_RESOLVER_FLAG = "--host-resolver-rules="
_HOSTNAME = re.compile(r"^[a-z0-9]([a-z0-9-]{0,62})(\.[a-z0-9]([a-z0-9-]{0,62}))*$")
DEFAULT_WS_PATH = "/secforge-browser"
DEFAULT_PORT = 3001
BLACKHOLE_PROXY = "http://127.0.0.1:9"
"""Proxy de lançamento do sidecar: só vale para contextos sem proxy próprio, e não responde."""

SERVER_SCRIPT = """
const cfg = JSON.parse(process.env.SECFORGE_BROWSER_SERVER_CONFIG);
delete process.env.SECFORGE_BROWSER_SERVER_CONFIG;
const { chromium } = require(cfg.package);
(async () => {
  const server = await chromium.launchServer({
    host: cfg.host,
    port: cfg.port,
    wsPath: cfg.wsPath,
    headless: true,
    chromiumSandbox: cfg.sandbox,
    args: cfg.args,
    proxy: { server: cfg.proxy, bypass: "<-loopback>" },
  });
  process.stdout.write("secforge-browser pronto em " + cfg.host + ":" + cfg.port + "\\n");
  const stop = async () => { await server.close(); process.exit(0); };
  process.on("SIGTERM", stop);
  process.on("SIGINT", stop);
})().catch((err) => {
  const detail = String((err && err.message) || err);
  process.stderr.write("falha ao iniciar o Chromium: " + detail + "\\n");
  process.exit(1);
});
"""


class BrowserEndpointError(ValueError):
    """`SECFORGE_BROWSER_ENDPOINT` não é um endereço `ws://` ou `wss://` válido."""


def valid_hostname(name: str) -> bool:
    """Nome simples de host (minúsculas, dígitos, hífen e pontos), sem curinga nem IP."""
    return bool(_HOSTNAME.fullmatch(name)) and not name.replace(".", "").isdigit()


@dataclass(frozen=True)
class BrowserRuntime:
    """Onde o Chromium roda: no processo (padrão) ou no sidecar do modo endurecido."""

    endpoint: str | None = None
    proxy_name: str | None = None
    """Nome da aplicação na rede interna, liberado no sidecar; sem ele, anuncia-se o IP."""

    def __post_init__(self) -> None:
        if self.proxy_name is not None and not valid_hostname(self.proxy_name):
            raise BrowserEndpointError(f"{PROXY_NAME_ENV} precisa ser um nome de host simples")
        if self.endpoint is None:
            return
        parts = urlsplit(self.endpoint)
        if parts.scheme not in {"ws", "wss"} or not parts.hostname or parts.port is None:
            raise BrowserEndpointError(
                f"{ENDPOINT_ENV} precisa ser ws://host:porta/caminho (recebido: {self.endpoint!r})"
            )
        if parts.username or parts.password or parts.query or parts.fragment:
            raise BrowserEndpointError(f"{ENDPOINT_ENV} não aceita credenciais, query ou fragmento")

    @classmethod
    def from_env(cls) -> BrowserRuntime:
        value = os.environ.get(ENDPOINT_ENV, "").strip()
        name = os.environ.get(PROXY_NAME_ENV, "").strip()
        return cls(endpoint=value or None, proxy_name=name or None)

    @property
    def remote(self) -> bool:
        return self.endpoint is not None

    @property
    def label(self) -> str:
        return "sidecar (modo endurecido)" if self.remote else "local"

    def proxy_host(self) -> str:
        """Endereço em que o egress proxy escuta: o da aplicação na rota até o sidecar."""
        if self.endpoint is None:
            return "127.0.0.1"
        parts = urlsplit(self.endpoint)
        if parts.hostname is None or parts.port is None:  # validado no __post_init__
            raise BrowserEndpointError(f"{ENDPOINT_ENV} inválido")
        return local_address_toward(parts.hostname, parts.port)

    def context_proxy(self, proxy: EgressProxy) -> ProxySettings | None:
        """Proxy do contexto: no sidecar, o egress proxy da aplicação com a credencial da sessão."""
        if not self.remote:
            return None
        if proxy.credentials is None:
            raise RuntimeError("o proxy do modo endurecido precisa de credencial")
        user, password = proxy.credentials
        server = proxy.url
        if self.proxy_name is not None:
            server = f"http://{self.proxy_name}:{proxy.address[1]}"
        return {
            "server": server,
            "bypass": "<-loopback>",
            "username": user,
            "password": password,
        }


def local_address_toward(host: str, port: int) -> str:
    """IP local que o sistema usaria para chegar a `host` (sem enviar pacotes: UDP connect)."""
    try:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_DGRAM)
    except socket.gaierror as exc:
        raise BrowserEndpointError(f"não foi possível resolver o sidecar {host!r}: {exc}") from exc
    family, _, _, _, address = infos[0]
    with socket.socket(family, socket.SOCK_DGRAM) as probe:
        probe.connect(address)
        return str(probe.getsockname()[0])


@dataclass(frozen=True)
class ServerConfig:
    host: str = "0.0.0.0"  # noqa: S104 - só dentro do contêiner do sidecar, na rede interna
    port: int = DEFAULT_PORT
    ws_path: str = DEFAULT_WS_PATH
    sandbox: bool = True
    proxy_hosts: tuple[str, ...] = ()
    """Nomes que o Chromium pode resolver: só o da aplicação, onde está o egress proxy."""

    def __post_init__(self) -> None:
        if not self.ws_path.startswith("/") or any(c.isspace() for c in self.ws_path):
            raise ValueError("o caminho do WebSocket precisa começar com '/' e não ter espaços")
        bad = [h for h in self.proxy_hosts if not valid_hostname(h)]
        if bad:
            raise ValueError(f"nome de host inválido para o proxy: {bad[0]!r}")


def chromium_args(proxy_hosts: tuple[str, ...]) -> list[str]:
    """`CHROMIUM_ARGS` com os nomes da aplicação fora do bloqueio de resolução."""
    from secforge.adapters.browser.adapter import CHROMIUM_ARGS  # noqa: PLC0415

    extra = "".join(f" , EXCLUDE {host}" for host in proxy_hosts)
    return [a + extra if a.startswith(HOST_RESOLVER_FLAG) else a for a in CHROMIUM_ARGS]


def _driver() -> tuple[str, Path]:
    """Node e pacote do driver que vêm com o Playwright para Python (mesma versão do cliente)."""
    from playwright._impl._driver import compute_driver_executable  # noqa: PLC0415

    node, cli = compute_driver_executable()
    return str(node), Path(cli).parent


def server_command(config: ServerConfig) -> tuple[list[str], dict[str, str]]:
    """Comando e ambiente do servidor; as opções do Chromium são fixadas aqui, não pelo cliente."""
    node, package = _driver()
    payload = {
        "package": str(package),
        "host": config.host,
        "port": config.port,
        "wsPath": config.ws_path,
        "sandbox": config.sandbox,
        "args": chromium_args(config.proxy_hosts),
        "proxy": BLACKHOLE_PROXY,
    }
    env = {**os.environ, "SECFORGE_BROWSER_SERVER_CONFIG": json.dumps(payload)}
    return [node, "-e", SERVER_SCRIPT], env


def serve_browser(config: ServerConfig) -> int:
    """Roda o servidor em primeiro plano e repassa SIGTERM/SIGINT; devolve o código de saída."""
    command, env = server_command(config)
    proc = subprocess.Popen(command, env=env)  # noqa: S603 - comando fixo, sem shell

    def forward(signum: int, _frame: object) -> None:
        proc.send_signal(signum)

    signal.signal(signal.SIGTERM, forward)
    signal.signal(signal.SIGINT, forward)
    code = proc.wait()
    sys.stdout.flush()
    return code
