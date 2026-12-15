# Perfis seccomp

| Arquivo | O que é |
|---|---|
| `moby-default.json` | Perfil seccomp padrão do Docker, copiado sem alterações de [moby/profiles](https://github.com/moby/profiles) (Apache-2.0) |
| `chromium.json` | Gerado por `scripts/seccomp_chromium.py`: o padrão acima com **uma** regra a mais, que libera `clone`, `unshare` e `chroot` para o sandbox de namespaces do Chromium |

UPSTREAM: `moby/profiles@9ee3204f0d0cfa19ca2c6a7b0fcf5a2b353954ae`, `seccomp/default.json`, sha256 `3320527d4568265ac97a077609b1bfd4cfd0d789eeb9239b7e094b1526675406`.

Por que existe, o que foi medido e quais alternativas foram descartadas: [ADR-0014](../../docs/adr/0014-chromium-em-container.md).

Uso:

```bash
docker run --cap-drop ALL --security-opt no-new-privileges \
  --security-opt seccomp=deploy/seccomp/chromium.json ...
```

O `compose.yaml` da raiz já aplica essas opções. Um teste confere que `chromium.json` é exatamente o padrão mais a regra do Chromium.
