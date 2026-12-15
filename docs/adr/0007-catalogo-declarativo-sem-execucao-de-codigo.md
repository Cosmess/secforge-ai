# ADR-0007: Catálogo declarativo sem execução de código

- **Estado:** Aceito
- **Data:** 2026-12-15

## Contexto

Catálogos, perfis de chat e probes serão contribuídos pela comunidade e, no caso dos perfis, produzidos pelo Recorder. Formatos que executam código tornam cada contribuição um vetor de ataque.

## Decisão

Testcases, probes e perfis são YAML ou JSON, validados por JSON Schema com campos desconhecidos rejeitados, versionados e com ID estável. Não há JavaScript arbitrário, comandos de shell, templates executáveis nem passos de navegação não aprovados. Perfis de browser guardam apenas seletores, URL e limites, nunca senhas ou cookies. Alterações de DOM, domínio ou autenticação exigem revalidação do perfil.

## Alternativas consideradas

- Plugins em Python: flexíveis, mas executam código de terceiros no mesmo processo.
- DSL com expressões: superfície de interpretação difícil de auditar.

## Consequências

Algumas verificações mais complexas exigem novo tipo de verificador implementado no núcleo, revisado e testado, em vez de código no catálogo.
