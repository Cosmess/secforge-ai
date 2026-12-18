# ADR-0039: Documentação em vários idiomas

- **Estado:** Aceito
- **Data:** 2026-12-18

## Contexto

O projeto é escrito em português, mas o público de uma ferramenta open source de segurança é internacional. A página do repositório no GitHub mostra o `README.md`, e a maioria dos visitantes espera inglês. Há também interesse em chinês simplificado e russo.

Traduções ficam desatualizadas sem aviso: uma mudança no original não diz nada ao tradutor, e a versão traduzida passa a descrever um comportamento que já não existe. Num projeto de segurança, um guia de uso desatualizado pode levar alguém a operar fora do escopo autorizado.

## Decisão

- **Fonte da verdade em português.** A documentação continua escrita em português. As traduções derivam dela e dizem no topo que, em caso de diferença, vale o original.
- **README principal em inglês.** O `README.md` é a tradução em inglês, porque é o que o GitHub mostra primeiro. O original passa a ser o `README.pt-BR.md`. Há também `README.zh-CN.md` e `README.ru.md`. Cada README tem no topo os links para os outros idiomas.
- **Subconjunto traduzido.** São traduzidos o README e os guias que um usuário novo lê: instalação, uso e modelo de ameaças, em `docs/<idioma>/` (`en`, `zh-CN`, `ru`). ADRs, SPEC, progresso, arquitetura e operação ficam só em português: são registros de engenharia que mudam a cada PR.
- **Marcador de origem.** A primeira linha de cada tradução é `<!-- i18n-source: <fonte> sha256:<hash> -->`, com o hash da fonte no momento da tradução.
- **Verificação.** `scripts/check_translations.py` confere cada tradução esperada:
  - presença;
  - marcador;
  - número de blocos de código igual ao da fonte;
  - links relativos que levam a arquivos existentes.

  Um teste da suíte falha se houver erro estrutural. Uma fonte com hash diferente do marcador é **desatualização**, e o CI a mostra como aviso, sem falhar: uma correção no original não deve esperar as três traduções.
- **Revisão.** As traduções em chinês e russo são assistidas por máquina e dizem isso no topo até a revisão de um falante nativo.

## Alternativas consideradas

- **Inglês como fonte da verdade:** exigiria reescrever 38 ADRs, a SPEC e o progresso, e mudar o idioma de trabalho do mantenedor. Não compensa agora.
- **Plataforma de tradução (Crowdin, Weblate):** útil com tradutores voluntários, mas acrescenta um serviço externo e credenciais para um volume pequeno. Pode ser revista quando houver contribuidores de tradução.
- **Falhar o CI com tradução desatualizada:** mantém tudo em dia, mas bloqueia qualquer correção de documentação até alguém traduzir para três idiomas.
- **Traduzir toda a documentação:** multiplica por quatro o custo de manter documentos que mudam a cada PR.

## Consequências

- Visitantes de outros idiomas entendem o que é a ferramenta, como instalar e usar, e quais são os limites de segurança.
- Uma mudança no README ou num guia traduzido gera aviso até que as traduções sejam atualizadas e o hash do marcador seja renovado.
- A interface e as mensagens da CLI e da API continuam em português. A tradução delas está nas próximas etapas.
