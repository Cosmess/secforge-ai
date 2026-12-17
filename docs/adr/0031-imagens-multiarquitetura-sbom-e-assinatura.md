# ADR-0031: Imagens multiarquitetura no GHCR, SBOM e assinatura

- **Estado:** Aceito
- **Data:** 2026-12-17

## Contexto

A SPEC (§13 e o M5) pede:
- imagens versionadas em `ghcr.io/cosmess/secforge-ai`;
- `linux/amd64` e `linux/arm64` testadas separadamente, sem declarar suporte a uma arquitetura que não foi validada;
- SBOM, assinatura, proveniência e digests fixados.

Até aqui o CI construía e verificava a imagem só em amd64, e nada era publicado.

A imagem inclui o Chromium do Playwright com sandbox e um perfil seccomp próprio (ADR-0014). Emular arm64 com QEMU num runner amd64 não provaria que o sandbox e as syscalls do Chromium funcionam em arm64.

## Decisão

**Cada arquitetura no seu runner nativo.**
- `ubuntu-26.04` para amd64 e `ubuntu-26.04-arm` para arm64, tanto no CI de cada PR quanto na release. Não há emulação.
- O build usa `docker buildx build --provenance=false --sbom=false --load`, que gera uma imagem de uma só plataforma.
- As mesmas verificações rodam nas duas arquiteturas, em `scripts/smoke_container.sh`:
  - arquitetura esperada;
  - usuário não-root;
  - sandbox do Chromium com o perfil seccomp;
  - laboratório browser e MCP;
  - plataforma completa (`smoke_platform.sh`);
  - falha fechada sem o perfil.

**Publicação só por tag `vX.Y.Z`** (`.github/workflows/release.yml`):
1. **build** (por arquitetura, nativo):
   - confere que a tag é igual à versão do pacote;
   - constrói com os rótulos OCI de versão e revisão;
   - roda as verificações;
   - gera o SBOM SPDX com Syft (`anchore/sbom-action`) e confere que ele lista o runtime;
   - só então faz o push de `:<versão>-<arch>`.
2. **publish**:
   - cria o índice multiarquitetura `:<versão>` e `:<major.minor>` com `docker buildx imagetools create`, a partir dos digests;
   - assina o índice e cada imagem com **cosign keyless**: o certificado é emitido pelo Fulcio para o OIDC do workflow, sem chave guardada no repositório;
   - anexa o SBOM de cada arquitetura como atestação `spdxjson`;
   - gera a proveniência SLSA com `actions/attest-build-provenance`;
   - verifica a assinatura antes de terminar.

**Sem `latest`.** Quem instala fixa uma versão ou, melhor, um digest.

**Ensaio em PR.** PRs que mudam o fluxo, o `Dockerfile` ou o script rodam o job **build** inteiro, sem login, push, assinatura nem atestação.

**Permissões mínimas.**
- `contents: read` por padrão;
- `packages: write` só nos jobs que publicam;
- `id-token: write` e `attestations: write` só no publish.

Actions fixadas por SHA, como no resto do CI.

## Alternativas consideradas

- **QEMU e `buildx --platform linux/amd64,linux/arm64` num só runner.** Recusada: o build emulado não roda o Chromium nem o sandbox de verdade. A SPEC proíbe declarar suporte sem validar.
- **Chave de assinatura própria (`cosign generate-key-pair`).** Recusada: exigiria guardar e rotacionar uma chave privada como segredo do repositório. O keyless liga a assinatura ao workflow e à tag, verificáveis publicamente.
- **SBOM pelo BuildKit (`--sbom=true`).** Adiada: o Syft dá o mesmo SPDX, roda na imagem já testada e permite conferir o conteúdo antes da publicação.
- **Trivy no fluxo de release.** Fora desta entrega. A SCA de dependências Python e npm já roda no CI (`pip-audit`, `npm audit`). A varredura da imagem fica registrada como pendência.

## Consequências

- O suporte declarado é exatamente o testado: linux/amd64 e linux/arm64, em runners do GitHub.
- O caminho de publicação (login, push, índice, assinatura, atestações) só roda de verdade na primeira tag. O ensaio em PR cobre o build, as verificações e o SBOM.
- Um pacote novo no GHCR nasce privado. Na primeira publicação, o dono do repositório precisa torná-lo público nas configurações do pacote.
- Verificação para quem instala, em [`docs/operations.md`](../operations.md).
