# ADR-0041: Mensagens da CLI e da API em vários idiomas

- **Estado:** Aceito
- **Data:** 2026-12-18

## Contexto

Os ADRs 0039 e 0040 traduziram a documentação e a interface. A CLI e as mensagens de erro da API continuavam só em português. Quem usa a interface em inglês via erros em português, e a ajuda da CLI também.

Valem as mesmas restrições do ADR-0040: nenhuma dependência nova sem necessidade, e um texto traduzido não pode mudar o que é registrado como evidência ou auditoria.

## Decisão

- **Sem biblioteca externa** (gettext, Babel). Um módulo `secforge.i18n`:
  - `tr(chave, **parâmetros)` devolve texto, com `{parâmetro}` interpolado;
  - plural pelas regras do CLDR para inteiros, escolhido por `count`;
  - o português é a fonte, e chave sem tradução cai nele.
- **Catálogos em Python por área** (`cli`, `api`, `store`), em `secforge/i18n/messages/`. Um teste confere que os quatro idiomas têm as mesmas chaves, os mesmos parâmetros e as formas de plural de cada língua.
- **Idioma atual numa variável de contexto** (`contextvars`):
  - **API:** um middleware ASGI, a camada mais externa, lê o `Accept-Language` de cada requisição. Assim o idioma vale também para os erros de host, origem e token. A resposta leva `Content-Language` e `Vary: Accept-Language`. A interface manda o idioma escolhido nela (ADR-0040).
  - **CLI e processo:** `SECFORGE_LANG`, depois `LC_ALL`, `LC_MESSAGES` e `LANG`. Sem valor suportado (por exemplo, `C.UTF-8`), vale o português. A ajuda dos comandos é montada na importação, por isso o idioma vem do ambiente e não de uma opção `--lang`.
- **O que se traduz:** a ajuda e a saída da CLI, o `doctor` e o `detail` dos erros que a API devolve, inclusive os do repositório e do ciclo de vida.
- **O que não se traduz:**
  - o que é gravado como dado: motivos do policy engine, eventos de auditoria e o que vai para o banco;
  - o conteúdo dos relatórios e das evidências;
  - as descrições do OpenAPI e dos JSON Schemas;
  - identificadores, enums, nomes de comandos e opções, e os códigos de saída;
  - o texto do laboratório sintético;
  - os erros de validação gerados pelo Pydantic.

## Alternativas consideradas

- **gettext com arquivos `.po`:** padrão consagrado, mas exige compilar `.mo`, ferramentas extras e não dá a conferência de parâmetros por teste. Pode voltar se um tradutor externo precisar de ferramentas de `.po`.
- **Códigos de erro estáveis e tradução só no cliente:** separa melhor dado e apresentação, mas exige mudar o contrato de todos os erros e deixa a CLI e os clientes da API sem tradução.
- **Opção global `--lang`:** não alcança a ajuda gerada na importação; a variável `SECFORGE_LANG` cobre o caso.

## Consequências

- A CLI segue o locale da máquina. Quem tem `LANG=en_US.UTF-8` passa a ver a CLI em inglês. Scripts que leem a saída devem fixar `SECFORGE_LANG=pt-BR` ou, melhor, usar as saídas em JSON (relatórios, `--format json`, onde existe) e os códigos de saída.
- Uma mensagem de erro criada no worker, fora de requisição, sai no idioma do processo e pode ser gravada assim (por exemplo, o erro de uma avaliação que falhou).
- A suíte fixa `SECFORGE_LANG=pt-BR` em `tests/conftest.py`, e os testes de i18n trocam o idioma por contexto.
- As traduções em chinês e russo são assistidas por máquina e aguardam revisão de um falante nativo.
