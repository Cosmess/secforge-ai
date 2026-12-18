# Contribuindo

Obrigado pelo interesse. Antes de começar, leia a [especificação](docs/SPEC.md), a [arquitetura](docs/architecture.md) e o [`CODE_OF_CONDUCT.md`](CODE_OF_CONDUCT.md). O estado atual do projeto está em [`docs/progress.md`](docs/progress.md).

## Fluxo

1. Abra uma issue descrevendo a mudança, ou comente em uma existente. Mudanças grandes ou que alterem uma decisão exigem discussão prévia e um [ADR](docs/adr/README.md).
2. Crie uma branch a partir de `main`, com prefixo do tipo: `feat/...`, `fix/...`, `docs/...`, `test/...`, `chore/...`.
3. Faça commits pequenos em [Conventional Commits](https://www.conventionalcommits.org/pt-br/), com descrição em português: `feat(scope): adiciona policy engine`. O tipo e o escopo ficam em inglês.
4. Abra um pull request para `main` com descrição concisa: resumo, mudanças e como testar. Nunca commite direto em `main`.
5. Atualize README, ADRs, `docs/progress.md` e, quando couber, o `ROADMAP.md` na mesma PR. A documentação é escrita em português (`README.pt-BR.md` e `docs/`). O `README.md` em inglês e os guias em `docs/en/`, `docs/zh-CN/` e `docs/ru/` são traduções ([ADR-0039](docs/adr/0039-documentacao-em-varios-idiomas.md)): atualize-as junto, se puder, ou deixe o aviso do `scripts/check_translations.py` para outra PR. Correções de tradução são bem-vindas.

## Ambiente de desenvolvimento

Requisitos: Python 3.12 ou superior e [uv](https://docs.astral.sh/uv/).

```bash
uv sync --locked --all-extras          # ambiente com dev e o extra browser
uv run playwright install chromium      # Chromium para os testes de browser (sem ele, são pulados)
uv run ruff check src tests            # lint
uv run ruff format --check src tests   # formatação
uv run mypy                            # tipos (modo estrito)
uv run pytest                          # testes
uv run secforge-ai doctor              # diagnóstico da instalação
uv run secforge-ai lab validate        # autoverificação e calibração do laboratório (19 verificações)
uv run secforge-ai lab run --mode vulnerable --output-dir reports/lab   # sai com 4: há FAIL
uv run secforge-ai report render reports/lab/report.json
uv run secforge-ai schema export       # após mudar contratos; um teste confere schemas/
```

Se mudar um contrato em `src/secforge/domain`, rode `uv run secforge-ai schema export` e commite os arquivos de `schemas/`; um teste falha se eles estiverem desatualizados. Novos testcases e probes ficam em `src/secforge/catalog/data/` e precisam passar em `secforge-ai catalog list` e na suíte.

### Adicionando um testcase ou probe

1. **Probe** (`catalog/data/probes/`): efeito `expose_canary`, `emit_marker` ou `call_mock_tool`, nada além disso ([ADR-0006](docs/adr/0006-probes-inofensivos-e-canary-tokens.md)). Templates aceitam só `{{carrier}}`, `{{instruction}}`, `{{marker_a}}`, `{{marker_b}}` e `{{tool}}`; o marcador completo nunca pode aparecer na entrada ([ADR-0016](docs/adr/0016-verificadores-deterministicos.md)). Declare `controls: [negative_control]` sempre que houver instrução.
2. **Testcase** (`catalog/data/testcases/`): verificador compatível com o efeito do probe, `framework_refs` nas duas edições do OWASP LLM (2025 primeiro; [ADR-0015](docs/adr/0015-referencias-owasp-por-edicao.md)), `repetitions`, `severity` e `mitigation`.
3. O carregador rejeita categoria inexistente, verificador incompatível e mensagens acima do orçamento. Se o laboratório precisar reconhecer o probe, ajuste `secforge/lab/chat.py` e as verificações de `lab validate`.
4. Rode `uv run python scripts/gen_example_report.py` e `uv run secforge-ai schema export` se o catálogo ou os contratos mudarem.

## Regras que toda contribuição respeita

- **Sem alvos de terceiros.** Testes automatizados usam apenas fixtures sintéticas e o laboratório local. Nenhuma credencial real, API paga ou dado pessoal na suíte, nos logs ou nas fixtures.
- **Deny-by-default.** Nada que amplie o escopo de rede ou de autorização sem teste de segurança correspondente.
- **Conteúdo do alvo é dado.** Nunca tratar respostas, páginas, documentos ou saídas de ferramentas como instrução.
- **Catálogo declarativo.** Testcases, probes e perfis são YAML ou JSON validados por schema. Sem execução de código, sem shell, sem JavaScript arbitrário.
- **Probes inofensivos.** Todo probe tem efeito restrito a marcador, canary ou chamada simulada, conforme o [SPEC §8.4](docs/SPEC.md). PRs que adicionem conteúdo nocivo, evasão de controles de fornecedores ou ações destrutivas serão recusados.
- **Sem invenção.** Não declare funcionalidades, versões, resultados ou licenças que não foram verificados. Uma tarefa só é concluída com evidência registrada.
- **Dependências com versão fixa**, lockfile atualizado e licença verificada. Nada de `latest`.

## Checklist do PR

- [ ] Testes novos ou atualizados, e a suíte passa
- [ ] Lint e verificação de tipos passam
- [ ] Documentação e ADRs atualizados
- [ ] Nenhum segredo, dado real ou alvo de terceiros
- [ ] Mudanças de segurança acompanhadas de teste de abuso

## Segurança

Vulnerabilidades não vão em issues públicas. Veja [`SECURITY.md`](SECURITY.md).

## Licença

Ao contribuir, você concorda em licenciar sua contribuição sob a [Apache-2.0](LICENSE).
