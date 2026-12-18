# Processo de release

Como publicar uma versão do SecForge AI. A tag dispara o workflow [`release.yml`](../.github/workflows/release.yml), que publica a imagem no GHCR ([ADR-0031](adr/0031-imagens-multiarquitetura-sbom-e-assinatura.md)). Uma tag publicada não deve ser movida nem reaproveitada: para corrigir, lance uma nova versão.

## 1. Preparar (PR normal)

1. Atualize `version` no `pyproject.toml` (sem sufixo `.devN`) e o `uv.lock` (`uv lock`).
2. Regere os artefatos que carregam a versão, e os testes conferem cada um:
   ```bash
   uv run python scripts/export_openapi.py && npm --prefix web run gen:api
   uv run python scripts/gen_example_report.py
   ```
3. No `CHANGELOG.md`, mova o conteúdo de `[Não lançado]` para `## [X.Y.Z] - AAAA-MM-DD`, deixe `[Não lançado]` vazio e atualize os links do fim do arquivo.
4. Atualize `ROADMAP.md` e `docs/progress.md`. Abra a PR e faça o merge com o CI verde, inclusive o job **Container** nas duas arquiteturas.

## 2. Publicar (tag)

Só o mantenedor, a partir da `main` atualizada:

```bash
git switch main && git pull --ff-only
git tag -a vX.Y.Z -m "vX.Y.Z"
git push origin vX.Y.Z
```

Se a data da tag diferir da do CHANGELOG, corrija a data numa PR antes de criar a tag.

O workflow então:
- confere que a tag é igual à versão do `pyproject.toml`;
- constrói e verifica a imagem em runners nativos `amd64` e `arm64` e gera o SBOM de cada uma;
- publica `ghcr.io/cosmess/secforge-ai:X.Y.Z` e `:X.Y` (sem `latest`);
- assina o índice e cada arquitetura com cosign keyless, anexa o SBOM como atestação e a proveniência SLSA;
- verifica a assinatura antes de terminar.

## 3. Depois da publicação

1. **Visibilidade do pacote.** Na primeira publicação, o GHCR cria o pacote como privado. Em *Package settings*, mude para público.
2. **Verificação externa.** De uma máquina sem login no GHCR, rode os comandos de [`operations.md`](operations.md#imagem-publicada-ghcr): `cosign verify`, `cosign verify-attestation` e `gh attestation verify`.
3. **Release no GitHub.** Crie a release com o trecho do CHANGELOG da versão:
   ```bash
   awk '/^## \[X.Y.Z\]/{f=1;next} /^## \[/{f=0} f' CHANGELOG.md > /tmp/notes.md
   gh release create vX.Y.Z --title "vX.Y.Z" --notes-file /tmp/notes.md --verify-tag
   ```
4. Registre a publicação em `docs/progress.md`: tag, run do workflow e digests.

## Se algo falhar

- **Falha no job de build** (build, verificação ou SBOM): o índice `:X.Y.Z` não foi criado; no máximo, uma imagem por arquitetura (`:X.Y.Z-amd64` ou `:X.Y.Z-arm64`) foi enviada e será sobrescrita. Corrija numa PR, apague a tag (`git push --delete origin vX.Y.Z` e `git tag -d vX.Y.Z`) e crie-a de novo no commit corrigido.
- **Falha no job de publicação** (índice, assinatura ou atestação): a versão pode estar visível sem assinatura completa. Não reaproveite a tag. Lance `vX.Y.(Z+1)` e marque a versão incompleta no CHANGELOG.
