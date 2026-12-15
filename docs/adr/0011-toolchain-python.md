# ADR-0011: Toolchain Python

- **Estado:** Aceito
- **Data:** 2026-12-15

## Contexto

A spec exige builds reproduzíveis, lockfile, tipagem e testes automatizados desde o M0, e a instalação precisa funcionar também sem ferramentas especiais.

## Decisão

- **Python >= 3.12**, testado em 3.12 e 3.14 no CI.
- **uv** para lockfile (`uv.lock`) e ambientes; versão do uv fixada no CI. A instalação com `pip install .` continua suportada.
- **hatchling** como backend de build; o catálogo embutido é empacotado como dado do pacote (`src/secforge/catalog/data`), para funcionar em qualquer diretório e dentro da imagem.
- **Ruff** para lint e formatação, **mypy** em modo estrito com o plugin do Pydantic, **pytest** para testes.
- **CI** no GitHub Actions com actions fixadas por SHA, permissões mínimas, `pip-audit` nas dependências de runtime e gitleaks para segredos. **Dependabot** semanal para dependências e actions.

## Alternativas consideradas

- Poetry ou PDM: equivalentes, mas o uv é mais rápido e o lockfile é universal entre plataformas.
- Sem lockfile: viola a exigência de reprodutibilidade.

## Consequências

Contribuidores precisam do uv para reproduzir exatamente o ambiente do CI; quem só quer usar a CLI pode instalar com pip. Atualizações de dependências chegam por PR do Dependabot e passam pelo CI.
