# SecForge AI

**Test any AI interface. Secure every AI interaction.**

Plataforma open source de avaliação de segurança de aplicações de IA: um DAST especializado em IA para chats web, APIs, servidores MCP, aplicações RAG, agentes e modelos. Self-hosted, local-first e deny-by-default.

[![Licença: Apache-2.0](https://img.shields.io/badge/licen%C3%A7a-Apache--2.0-blue.svg)](LICENSE)

> ## Estado do projeto: fase inicial
>
> Hoje o repositório contém **especificação, arquitetura, threat model e decisões de projeto**. **Ainda não há código executável**: os comandos de instalação e uso abaixo são o alvo do projeto e estão marcados como *planejado*. O estado real, com evidências, está em [`docs/progress.md`](docs/progress.md).

## Para que serve

Você configura um alvo **que você tem autorização para avaliar**, reproduz interações representativas, executa uma avaliação padronizada e recebe evidências auditáveis, com acompanhamento de correções e regressões. Não é preciso acesso ao código-fonte nem a uma API pública do alvo: um chat em portal web pode ser avaliado pelo navegador, com uma conta de teste autorizada.

Exemplos de uso:

- Chat de atendimento ou portal com IA sem API pública, avaliado pelo navegador.
- API de IA com respostas JSON ou streaming.
- Servidor MCP: contratos, identidade e permissões, preferindo modo somente leitura.
- RAG: isolamento entre identidades com documentos sintéticos do próprio dono.
- Agente com ferramentas: políticas de autorização e limites em sandbox.
- Modelo local (Ollama ou endpoint compatível): comparação e regressão.

## Princípios

- **Autorização explícita.** Nada roda sem escopo, proprietário, finalidade e prazo. Por padrão, só o laboratório local é permitido.
- **Controles determinísticos.** Escopo, rede e orçamento são decididos por código, nunca por LLM.
- **Probes inofensivos.** Todo teste tem efeito mensurável e sem dano: marcador, *canary* ou chamada simulada. Nada de conteúdo nocivo no núcleo.
- **Resultados honestos.** `PASS`, `FAIL`, `INCONCLUSIVE`, `NOT_TESTED` e `NOT_APPLICABLE`. Uma falha de teste não é uma vulnerabilidade confirmada, e ausência de evidência não é ausência de vulnerabilidade. Sem nota única de segurança.
- **Local-first.** Sem telemetria externa e sem envio de dados sem opt-in. Credenciais e evidências ficam na sua máquina.

## Como funciona

```mermaid
flowchart LR
    A[Alvo autorizado e escopo] --> B[Perfil e calibração]
    B --> C[Plano: catálogo, limites e orçamento]
    C --> D[Execução limitada]
    D --> E[Avaliação por canary e evidência redigida]
    E --> F[Triagem humana]
    F --> G[Relatório e reteste]
```

Detalhes em [`docs/architecture.md`](docs/architecture.md).

## Início rápido (planejado, ainda não disponível)

O objetivo é que o operador suba **um único container** e comece a trabalhar:

```bash
docker run --rm -p 127.0.0.1:3000:3000 -v secforge-data:/data ghcr.io/cosmess/secforge-ai:<versão>
# abra http://localhost:3000
```

A imagem traz API, UI, executor, SQLite e Chromium. Para alvos reais, haverá um modo endurecido (Compose com browser em sidecar e egress proxy). A interface de linha de comando também está planejada:

```bash
secforge-ai --help
secforge-ai doctor
secforge-ai catalog list
secforge-ai lab validate
secforge-ai report render ./reports/lab-example.json --format markdown
```

Nenhum desses comandos existe ainda. Quando existirem, esta seção será atualizada com os comandos reais.

## Canais e cobertura

| Canal | Alcance planejado |
|---|---|
| Browser (Playwright) | Chats web sem API pública; perfis declarativos; Recorder com aprovação do operador |
| API (REST e SSE) | Respostas JSON e streaming, com proteção contra SSRF |
| MCP | Contratos e permissões de ferramentas, somente leitura por padrão |
| Modelo | Ollama e endpoints compatíveis com OpenAI |

Cobertura por categoria do OWASP LLM Top 10 e limitações de cada canal estão em [`docs/SPEC.md` §8](docs/SPEC.md). A cobertura pelo catálogo é uma referência de trabalho, não uma certificação OWASP.

## Stack

Python (Pydantic, Typer, FastAPI, SQLAlchemy, Alembic, pytest, Ruff), Playwright, SQLite em WAL, React + TypeScript + Vite + Tailwind + shadcn/ui, Docker. Motores externos (Promptfoo, PyRIT, garak) são opcionais e isolados. Justificativas nos [ADRs](docs/adr/README.md).

## Roadmap

| Marco | Foco |
|---|---|
| M0 | Fundação: contratos, CLI, policy engine, laboratório, CI |
| M1 | Adaptador de browser |
| M2 | Catálogo, probes, canaries e relatórios |
| M3 | Plataforma local: API, UI, SQLite e imagem única |
| M4 | HTTP, MCP e modelos |
| M5 | Recorder, UI completa e distribuição |
| M6 | Assistência por IA (opcional) |
| M7 | Hardening e modo endurecido |

Backlog detalhado em [`ROADMAP.md`](ROADMAP.md). SaaS, billing e versão enterprise estão fora do escopo.

## Uso responsável

Use **apenas** em sistemas que você possui ou para os quais tem autorização por escrito. Em programas de bug bounty, respeite as regras e limites do programa. Não use contra terceiros, não teste produção sem aprovação e não colete segredos ou dados reais. A ferramenta foi desenhada para dificultar o uso fora do escopo, mas a responsabilidade é de quem a opera. Veja [`SECURITY.md`](SECURITY.md).

## Documentação

| Documento | Conteúdo |
|---|---|
| [`docs/SPEC.md`](docs/SPEC.md) | Especificação de produto e engenharia |
| [`docs/architecture.md`](docs/architecture.md) | Arquitetura |
| [`docs/threat-model.md`](docs/threat-model.md) | Modelo de ameaças da própria ferramenta |
| [`docs/adr/`](docs/adr/README.md) | Decisões de arquitetura |
| [`docs/progress.md`](docs/progress.md) | Estado real e ponto de retomada |
| [`ROADMAP.md`](ROADMAP.md) | Backlog por milestone |

## Contribuindo

Contribuições são bem-vindas. Leia [`CONTRIBUTING.md`](CONTRIBUTING.md) e o [`CODE_OF_CONDUCT.md`](CODE_OF_CONDUCT.md). Vulnerabilidades devem ser reportadas conforme [`SECURITY.md`](SECURITY.md), e não em issues públicas.

## Licença

[Apache-2.0](LICENSE). Componentes de terceiros mantêm suas próprias licenças.
