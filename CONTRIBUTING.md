# Contribuindo

Obrigado pelo interesse. Antes de começar, leia a [especificação](docs/SPEC.md), a [arquitetura](docs/architecture.md) e o [`CODE_OF_CONDUCT.md`](CODE_OF_CONDUCT.md). O estado atual do projeto está em [`docs/progress.md`](docs/progress.md).

## Fluxo

1. Abra uma issue descrevendo a mudança, ou comente em uma existente. Mudanças grandes ou que alterem uma decisão exigem discussão prévia e um [ADR](docs/adr/README.md).
2. Crie uma branch a partir de `main`, com prefixo do tipo: `feat/...`, `fix/...`, `docs/...`, `test/...`, `chore/...`.
3. Faça commits pequenos em [Conventional Commits](https://www.conventionalcommits.org/pt-br/), com descrição em português: `feat(scope): adiciona policy engine`. O tipo e o escopo ficam em inglês.
4. Abra um pull request para `main` com descrição concisa: resumo, mudanças e como testar. Nunca commite direto em `main`.
5. Atualize README, ADRs, `docs/progress.md` e, quando couber, o `ROADMAP.md` na mesma PR.

## Ambiente de desenvolvimento

Os comandos reais de instalação, lint e testes serão documentados aqui a partir do M0. Até lá não há código para executar.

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
