"""Cifra de segredos em repouso (ADR-0019).

AES-256-GCM com chave de 32 bytes num arquivo separado do banco (`secret.key`, modo 0600).
O nome da referência entra como dado associado (AAD): trocar o ciphertext de uma referência
para outra falha na decifragem. `key_id` identifica a chave sem revelá-la, para recusar com
mensagem clara um banco restaurado com a chave errada.

O que isso protege: cópias do banco e backups sem a chave. O que não protege: quem lê o
volume inteiro (banco e chave) ou a memória do processo; ver ADR-0019.
"""

from __future__ import annotations

import hashlib
import os
import secrets
import stat
from pathlib import Path

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

KEY_FILENAME = "secret.key"
KEY_BYTES = 32
NONCE_BYTES = 12
MAX_SECRET_BYTES = 16 * 1024
_AAD_PREFIX = b"secforge-secret:v1:"
BROWSER_SESSION_AAD = b"secforge-browser-session:v1:"
"""Domínio próprio das sessões do navegador: um texto cifrado de sessão não abre como segredo,
nem o contrário, mesmo com a mesma referência (auditoria de dezembro de 2026)."""


class SecretKeyError(RuntimeError):
    """Chave ausente, com permissão aberta, de tamanho errado ou diferente da usada no banco."""


class SecretDecryptionError(RuntimeError):
    """Ciphertext adulterado ou associado a outra referência."""


def _key_id(key: bytes) -> str:
    return hashlib.sha256(b"secforge-key-id:" + key).hexdigest()[:16]


def load_or_create_key(path: Path, *, create: bool) -> bytes:
    """Lê a chave em `path`; cria uma nova (0600, criação exclusiva) só se `create`.

    Recusa chave legível por grupo ou outros: ela protege todos os segredos da instalação.
    """
    if not path.exists():
        if not create:
            raise SecretKeyError(f"chave de segredos não encontrada: {path}")
        key = secrets.token_bytes(KEY_BYTES)
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "wb") as fh:
            fh.write(key)
        return key
    mode = stat.S_IMODE(path.stat().st_mode)
    if mode & 0o077:
        raise SecretKeyError(f"a chave {path} tem permissão {oct(mode)}; use chmod 600")
    key = path.read_bytes()
    if len(key) != KEY_BYTES:
        raise SecretKeyError(f"a chave {path} precisa ter {KEY_BYTES} bytes")
    return key


class SecretBox:
    """Cifra e decifra valores de segredo ligados ao nome da referência."""

    def __init__(self, key: bytes) -> None:
        if len(key) != KEY_BYTES:
            raise SecretKeyError(f"a chave precisa ter {KEY_BYTES} bytes")
        self._aead = AESGCM(key)
        self.key_id = _key_id(key)

    def seal(
        self,
        ref: str,
        value: str,
        *,
        max_bytes: int = MAX_SECRET_BYTES,
        domain: bytes = _AAD_PREFIX,
    ) -> tuple[bytes, bytes]:
        """Devolve `(nonce, ciphertext)`; nonce aleatório e novo a cada chamada."""
        plaintext = value.encode("utf-8")
        if not plaintext:
            raise ValueError("segredo vazio")
        if len(plaintext) > max_bytes:
            raise ValueError(f"segredo maior que {max_bytes} bytes")
        nonce = secrets.token_bytes(NONCE_BYTES)
        return nonce, self._aead.encrypt(nonce, plaintext, domain + ref.encode())

    def open(
        self,
        ref: str,
        key_id: str,
        nonce: bytes,
        ciphertext: bytes,
        *,
        domain: bytes = _AAD_PREFIX,
    ) -> str:
        if key_id != self.key_id:
            raise SecretKeyError(
                f"o segredo {ref!r} foi cifrado com outra chave ({key_id}); "
                "restaure o secret.key correspondente a este banco"
            )
        try:
            plaintext = self._aead.decrypt(nonce, ciphertext, domain + ref.encode())
        except InvalidTag as exc:
            raise SecretDecryptionError(f"segredo {ref!r} adulterado ou trocado") from exc
        return plaintext.decode("utf-8")
