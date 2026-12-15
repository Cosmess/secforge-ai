# ADR-0010: Escopo deny-by-default independente do LLM

- **Estado:** Aceito
- **Data:** 2026-12-15

## Contexto

A ferramenta interage com sistemas de terceiros e consome conteúdo não confiável. Uma falha de escopo equivale a atacar um alvo não autorizado. LLMs podem ser manipulados pelo conteúdo que processam.

## Decisão

Autorização, escopo, limites e rede são decididos exclusivamente por código determinístico (policy engine e executor de rede). Por padrão, só o laboratório é permitido. Alvos reais exigem autorização com proprietário, finalidade, prazo, hosts e portas. A política é imutável por job e revalidada no início e antes de cada interação. Nenhum componente de IA pode ampliar escopo, aprovar exceções, criar credenciais ou executar ações externas. Aprovação humana é vinculada à ação e expira.

## Alternativas consideradas

- Delegar partes da decisão a um agente: vulnerável a injeção.
- Escopo apenas por confiança no operador: sem proteção contra erro.

## Consequências

Mais atrito para cadastrar alvos. Esse atrito é intencional e é parte da proposta de valor: avaliações auditáveis e autorizadas. Não há verificação de propriedade do alvo; o risco residual é registrado no threat model.
