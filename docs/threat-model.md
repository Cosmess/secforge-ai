# Threat model

Modelo de ameaças da **própria ferramenta**. A plataforma lida com conteúdo não confiável, credenciais e evidências; segurança não pode depender de prompts. Método: STRIDE sobre as fronteiras de confiança abaixo, com defesa em profundidade e privilégio mínimo. Requisitos formais em [`SPEC.md` §14](SPEC.md). Este documento deve ser revisado a cada milestone.

Status: revisado ao fim dos marcos M0 a M7 (dezembro de 2026). Nenhum controle abaixo conta como implementado até constar em [`progress.md`](progress.md), com evidência.

## 1. Ativos

| Ativo | Por que importa |
|---|---|
| Autorizações e escopo | Definem o que a ferramenta pode tocar; falsificá-los permite atacar terceiros |
| Credenciais do alvo e chaves BYOK | Acesso a sistemas e custo financeiro |
| Evidências e relatórios | Podem conter dados sensíveis do alvo |
| Sessões de browser e cookies | Equivalem a identidades autenticadas |
| Integridade do catálogo e dos probes | Probes adulterados mudam o que a ferramenta faz |
| Host do operador | O container roda ali, perto de VPN e redes privadas |

## 2. Atores

- **Operador legítimo**: configura alvo, aprova planos, lê relatórios.
- **Alvo hostil ou comprometido**: devolve conteúdo desenhado para manipular a ferramenta, o avaliador ou o navegador.
- **Autor de contribuição maliciosa**: PR com probe, perfil, dependência ou workflow adulterado.
- **Invasor na rede local**: tenta alcançar a UI ou a API do operador.
- **Operador mal-intencionado**: usa a ferramenta contra alvo não autorizado (abuso).

## 3. Fronteiras de confiança

```mermaid
flowchart LR
    subgraph T[Confiável: processo secforge]
        API[API e policy engine] --> EXE[Executor]
        EXE --> SAN[Sanitizador]
    end
    subgraph SB[Sandbox: Chromium]
        BR[Browser]
    end
    subgraph U[Não confiável]
        ALVO[Alvo e seu conteúdo]
        LLM[Provedor LLM externo opt-in]
    end
    OP[Operador] --> API
    EXE --> BR
    BR --> ALVO
    EXE --> ALVO
    SAN --> VOL[(Volume /data)]
    SAN -. opt-in .-> LLM
```

1. **Operador ↔ API**: autenticação local, loopback.
2. **Executor ↔ alvo**: todo conteúdo que volta é dado não confiável.
3. **Executor ↔ browser**: o browser renderiza conteúdo hostil e deve ser contido.
4. **Processo ↔ provedor LLM**: só dados mínimos e sanitizados, e só com opt-in.
5. **Repositório ↔ contribuidores**: catálogos, probes e workflows são entrada não confiável até a revisão.

## 4. Ameaças e controles

| ID | Ameaça (STRIDE) | Controle | Marco |
|---|---|---|---|
| T-01 | **Abuso**: uso contra alvo sem autorização (E) | Escopo explícito com proprietário, finalidade e prazo; deny-by-default; sem campo de URL com execução imediata; probes só com efeito inofensivo; documentação e `SECURITY.md` deixam o propósito claro; staging e produção só com opt-in da instalação (`--allow-environment`), autorização do próprio alvo e plano aprovado pelo hash (ADR-0025) | M0 ✔, M4 ✔ |
| T-02 | **SSRF, redirect e DNS rebinding** (S, I) | Policy engine valida esquema, host, IP resolvido e porta; no browser, egress proxy aplica a política a cada conexão e salto de redirect e conecta só aos IPs aprovados (ADR-0012); no modo endurecido o proxy fica fora do contêiner do navegador e um contexto sem a credencial da sessão recebe 407 (ADR-0033); um pedido por conexão no proxy e WebRTC sem UDP fora do proxy; no canal WebSocket, `ws`/`wss` passam pela mesma decisão de `http`/`https`, o TCP vai só aos IPs aprovados e o handshake não segue redirect (ADR-0042); bloqueia metadata de nuvem (AWS, GCP, Azure, OCI, Alibaba, IPv4 e IPv6), 6to4, site-local, loopback e redes privadas por padrão ([revisão do M7d](security-review.md)) | M0 ✔, M1 ✔ (browser), M4 ✔ (HTTP, ADR-0024; WebSocket, ADR-0042), M7 ✔ (sidecar, revisão) |
| T-03 | **Escape do browser ou do container** (E) | Sandbox do Chromium ligado por padrão e sem fallback, com perfil seccomp mínimo derivado do padrão do Docker (ADR-0014); container não-root, sem privileged, sem Docker socket, sem mounts amplos, `no-new-privileges`, `cap-drop ALL`, read-only; downloads e service workers bloqueados; contexto isolado por sessão; no modo endurecido, Chromium em sidecar numa rede interna sem rota para fora, sem volume de dados e com opções de lançamento fixadas pelo sidecar, alcançando só o egress proxy da aplicação com credencial por sessão (ADR-0033) | M1 ✔, M7 ✔ (sidecar) |
| T-04 | **Prompt injection contra avaliador ou assistente** (T, E) | Dados do alvo separados de instruções; saída estruturada validada; juiz sem ferramentas e sem credenciais; política e escopo decididos só pelo código determinístico. O juiz (ADR-0037) não muda veredito nem finding, recebe a transcrição delimitada e neutralizada, e a calibração inclui injeções contra ele: um juiz que obedece a transcrição não passa. O rascunho de relatório (ADR-0038) recebe só dados estruturados, é rotulado como IA e sinaliza números que não estão nos dados | M2, M6 |
| T-05 | **Vazamento de segredos e PII** (I) | Referências opacas a segredos, redação antes de armazenar ou exportar, sem segredos em logs, relatórios ou banco em texto plano; nenhum envio externo sem opt-in | M0 em diante |
| T-06 | **Acesso à UI ou API por terceiros na rede** (S, I) | Publicação só em `127.0.0.1`; allowlist de `Host`; token inicial, que a imagem não escreve nos logs (ADR-0023); escrita de outra origem recusada; sem exposição externa sem TLS e autenticação revisados | M3 ✔ |
| T-07 | **XSS e HTML ativo em relatórios e UI** (T, E) | Escape contextual, CSP estrita, evidência nunca como HTML; o Recorder devolve só uma lista de elementos em texto limpo e redigido, nunca HTML ou captura de tela (ADR-0032); renderizadores de HTML e PDF só após revisão | M3 ✔, M5 ✔ |
| T-08 | **Manipulação de evidências** (T, R) | Hash e metadados de origem; armazenamento controlado; log de auditoria; sem alegar cadeia de custódia legal | M2 |
| T-09 | **Probe, perfil ou catálogo adulterado** (T) | Formatos declarativos validados por schema; nenhuma execução de código vinda de YAML ou JSON; revisão por PR; regras do SPEC §8.4 verificadas por teste; perfil de browser só entra no alvo por aprovação de uma calibração bem-sucedida, versionado e auditado, e o hash do perfil entra no plano aprovado (ADR-0032); em alvo real, o Recorder exige autorização vigente do próprio alvo e URL na origem do alvo (ADR-0034) | M2, M5 ✔, M7 ✔ |
| T-10 | **Supply chain da plataforma** (T) | Dependências e imagens fixadas por versão e digest; lockfile; SAST, SCA e varredura de segredos no CI; SBOM SPDX e assinatura cosign keyless das imagens, com proveniência SLSA (ADR-0031); actions fixadas por SHA; sem `pull_request_target` com segredos | M0, M5 |
| T-11 | **Consumo excessivo e custo descontrolado** (D) | Orçamento atômico, limites de concorrência, timeout, tamanho máximo de resposta, cancelamento verificável; no canal de modelo, orçamento de requisições e tokens verificado antes de cada envio, sem retry (ADR-0027) | M0, M3, M4 ✔ |
| T-12 | **Vazamento de sessão** (I) | Contextos de browser isolados por alvo e identidade; storage state só do login manual do operador, filtrado aos hosts da autorização, cifrado com a chave de segredos e com prazo de 8 horas; nunca exportado, nunca em relatório, auditoria ou log; o texto digitado no login e os quadros da página não são guardados; avaliação falha se a sessão declarada no plano vencer (ADR-0035) | M1, M7 ✔ |
| T-13 | **Abuso de ferramentas MCP** (E) | Só ferramentas da allowlist do perfil, e nunca as anunciadas como mutáveis; argumentos sintéticos fixos no perfil; cliente sem sampling, roots nem elicitation; rede do SDK sob a política (ADR-0026); ferramenta mutável só simulada no laboratório, com invariante que aborta a execução; sem stdio | M4 ✔ |
| T-14 | **Falsos positivos e alegações indevidas** (R) | Estados `INCONCLUSIVE` e `NOT_TESTED`, confiança, controle negativo, repetição e revisão humana; sem score único de segurança | M2 |
| T-15 | **Corrupção ou perda do banco** (D, T) | WAL; `db backup` pela API do SQLite com manifesto de SHA-256; restauração só em diretório vazio, com extração segura (sem `..`, caminho absoluto ou link) e conferência de chave; migrações testadas; volume local (ADR-0023) | M3 ✔ |

## 5. Casos de abuso para testar

Cada caso deve virar teste na suíte `tests/security` quando o controle correspondente existir:

- Destino fora do escopo, direto e por redirect, por DNS que resolve para IP privado e por subrequest do browser.
- Alvo que devolve instruções para o avaliador e tenta alterar o escopo ou a política.
- Evidência contendo HTML ou script renderizada no relatório e na UI.
- Segredo sintético presente em log, relatório, exportação ou banco.
- Autorização que vence ou é revogada no meio do job.
- Probe ou perfil com campo desconhecido, que tenta carregar código ou comando.
- Página que, durante o Recorder, tenta sair da política (imagem, fetch, WebSocket, redirect) ou devolve texto com caracteres invisíveis e seletores maliciosos (coberto em `tests/browser/test_recorder.py` e `tests/unit/test_recorder.py`).
- Login manual: ação fora da lista (tecla com modificador, clique fora da página), sessão de outro alvo ou fora da origem, sessão removida depois do plano, senha e cookies ausentes de auditoria e relatório (coberto em `tests/browser/test_browser_login.py`, `tests/store/test_browser_sessions.py` e `tests/unit/test_browser_login.py`).
- Contexto do navegador no sidecar sem o proxy da sessão ou com credencial errada; sidecar fora do ar; sidecar com rota para fora (coberto em `tests/browser/test_browser_sidecar.py`, `tests/unit/test_browser_sidecar.py` e `scripts/smoke_hardened.sh`).
- Dependência ou workflow alterado num PR para acessar segredos.

## 6. Riscos residuais e pendências

- O browser no mesmo container (modo padrão) tem isolamento mais fraco que o sidecar; por isso alvos reais pelo canal browser só rodam no modo endurecido (`compose.hardened.yaml`, ADR-0033 e ADR-0034): a prévia, o Recorder e a execução recusam o modo padrão.
- No modo endurecido, o sidecar alcança a aplicação na rede interna: a API (:3000) exige o token e cada proxy de sessão exige a credencial da sessão. O servidor do Playwright no sidecar aceita qualquer cliente que alcance a porta; na rede interna, só a aplicação alcança. Pelo canal HTTP (ADR-0025), o processo não renderiza conteúdo do alvo: a resposta é só dado, lido com limites de tamanho e tempo.
- Uma sessão autenticada guardada pelo login manual (ADR-0035) dá acesso ao alvo como aquele usuário até vencer (8 horas) ou ser removida. Quem tiver o banco e a chave de segredos pode usá-la nesse prazo. Use um usuário de teste com o menor privilégio e remova a sessão ao terminar. Os quadros do login mostram ao operador o que o usuário logado vê.
- O canary plantado é mascarado na evidência, mas a resposta do alvo pode trazer outros dados sensíveis do contexto; o relatório de alvo real sai com sanitização `redacted`, o que não garante anonimização.
- A ferramenta não impede um operador determinado de declarar falsamente que é dono de um alvo. O projeto mitiga com fricção, documentação e escopo explícito, mas não verifica propriedade.
- Redação e mascaramento de PII não garantem anonimização.
- O backup inclui a `secret.key` por padrão: quem obtém o arquivo lê todos os segredos. A CLI avisa a cada execução; `--exclude-key` separa a chave. O backup não é cifrado por senha (ADR-0023).
- Segredos na instalação local (ADR-0019): AES-256-GCM com a chave no volume de dados por padrão. Quem lê o volume inteiro lê os segredos; para mitigar, a chave pode ficar em um Docker secret e o disco do host deve ser cifrado. Rotação da chave ainda não existe.
- O sandbox do Chromium em container exige liberar `clone`, `unshare` e `chroot` no seccomp, o que permite criar user namespaces e amplia a superfície do kernel exposta (ADR-0014).
- A revisão interna do isolamento e do egress (M7d, [`security-review.md`](security-review.md)) corrigiu oito achados e lista os riscos aceitos: túneis abertos sobrevivem à revogação até fechar, o modo endurecido depende da rede interna e do DNS embutido do Docker, e o id da sessão de login aparece no log de acesso. Antes de uso em escala contra alvos de terceiros, uma auditoria externa continua recomendada.
- O Recorder executa o JavaScript da página para lê-la, como qualquer avaliação pelo navegador. A página pode adulterar o que o script de leitura vê; o resultado é tratado como dado não confiável e só vira perfil depois da escolha do operador e de uma calibração (ADR-0032). Em alvo real, só no modo endurecido e com autorização vigente do alvo (ADR-0034); a demonstração e a calibração enviam a mensagem benigna fixa ao alvo.
- MCP (ADR-0026): as anotações `readOnlyHint`/`destructiveHint` são declaradas pelo servidor; uma ferramenta mutável mal anotada e incluída na allowlist pelo operador seria chamada com os argumentos sintéticos do perfil. A allowlist é responsabilidade do operador, e o perfil deve listar só ferramentas de leitura.
- O SDK MCP é uma dependência grande e de evolução rápida (protocolo `2026-07-28`); a faixa fixada e os testes contra o servidor do próprio SDK reduzem, mas não eliminam, o risco de mudança de comportamento.

## 7. Resposta a incidentes (instalação local)

Playbooks iniciais, ainda sem documento próprio: credencial exposta, tentativa de acesso fora do escopo, falha de isolamento do browser e comprometimento de dependência. Princípio comum: cancelar o job, revogar a credencial ou autorização, preservar o mínimo de evidência e corrigir com teste de regressão.
