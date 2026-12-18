# ADR-0040: Interface em vários idiomas

- **Estado:** Aceito
- **Data:** 2026-12-18

## Contexto

O ADR-0039 traduziu a documentação para inglês, chinês simplificado e russo. A interface web continuava só em português, com os textos espalhados pelos componentes. Quem lê o README em outro idioma chegava a uma interface que não entende.

Uma ferramenta de segurança tem restrições próprias aqui:

- a CSP não permite estilo nem script inline, e a interface nunca injeta HTML;
- cada dependência nova amplia a cadeia de suprimentos (T-10);
- um texto traduzido errado ou faltando pode esconder um aviso de escopo ou de risco.

## Decisão

- **Sem biblioteca externa.** Uma camada pequena em `web/src/i18n/`:
  - `t(chave, parâmetros)` devolve texto;
  - `rich(chave, nós)` monta frases com elementos React no meio, como um `<code>`, sem HTML vindo da tradução;
  - plural pelo `Intl.PluralRules`, necessário para o russo;
  - datas e números pelo `toLocaleString` do idioma escolhido.
- **Catálogos tipados por área** (`common`, `target`, `assessment`, `browser`, `admin`). O português é a fonte. `defineMessages` faz o TypeScript exigir as mesmas chaves nos quatro idiomas, e um teste confere que cada tradução tem os mesmos parâmetros e nenhum texto vazio.
- **Idioma atual.** É um estado global simples, e a raiz da aplicação o assina com `useSyncExternalStore`. Trocar o idioma re-renderiza a árvore sem desmontá-la, então o que estiver digitado num formulário continua lá.
- **Escolha.** Vale a preferência salva no `localStorage` (`secforge.locale`, que não é dado sensível). Sem ela, o idioma do navegador; se não for suportado, português. Há um seletor no menu e na tela de acesso, e o `lang` do documento acompanha a escolha.
- **O que não se traduz:** valores de enum da API, comandos, identificadores e o texto vindo do alvo ou do servidor. Mensagens de erro da API ficam como o servidor as manda; a tradução delas está na etapa 3. Para isso, o cliente já manda o idioma escolhido em `Accept-Language` em toda chamada à API.

## Alternativas consideradas

- **i18next ou FormatJS:** maduras, mas trazem dezenas de KB e dependências transitivas para uma necessidade que cabe em menos de cem linhas. Podem voltar se surgirem formatos de mensagem que a camada própria não cobre (gênero, seleção).
- **Chaves soltas sem tipo:** mais simples, mas uma chave errada só aparece em tempo de execução.
- **Recarregar a página ao trocar o idioma:** perde o estado dos formulários e a sessão de eventos da avaliação em andamento.

## Consequências

- A interface sai em português, inglês, chinês simplificado e russo. As traduções em chinês e russo são assistidas por máquina e aguardam revisão de um falante nativo, como a documentação.
- Um texto novo na interface precisa de chave nos quatro idiomas, ou o build não compila.
- Os testes da interface rodam em português (idioma padrão sem preferência salva).
