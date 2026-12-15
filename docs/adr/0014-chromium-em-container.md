# ADR-0014: Chromium com sandbox dentro do container

- **Estado:** Aceito
- **Data:** 2026-12-15
- **Relaciona:** ADR-0005 (imagem única e modo endurecido), ADR-0012 (egress proxy)

## Contexto

O Chromium renderiza conteúdo hostil. Seu sandbox (namespaces de usuário, PID e rede, mais seccomp-bpf próprio) é a principal barreira entre uma página maliciosa e o processo do SecForge. O Playwright, por padrão, lança o Chromium **com `--no-sandbox`**, e muitos guias de Docker repetem essa flag ou recomendam `--cap-add SYS_ADMIN` ou `seccomp=unconfined`. Antes de decidir, medimos em um spike.

Ambiente: Docker 29.7.2 (Docker Desktop, linux/arm64, kernel 7.0), imagem `python:3.14-slim-trixie`, Playwright 1.66 com Chromium headless shell. Uma sonda (`scripts/probe_chromium_sandbox.py`) lança o Chromium e inspeciona o `/proc` do renderer: namespaces próprios, `Seccomp`, `CapEff` e presença de `--no-sandbox`.

| Configuração do container | `chromium_sandbox=True` | Renderer |
|---|---|---|
| Não-root, seccomp padrão do Docker | **não sobe** | n/a |
| Não-root, `--cap-drop ALL`, `no-new-privileges`, read-only, seccomp padrão | **não sobe** | n/a |
| Root, seccomp padrão | **não sobe** | n/a |
| Não-root, endurecido, `seccomp=unconfined` (só diagnóstico) | sobe | namespaces próprios de usuário, PID e rede; seccomp do Chromium ativo |
| Padrão + `clone`, `unshare` | não sobe | n/a |
| Padrão + `clone`, `chroot` | não sobe | n/a |
| **Padrão + `clone`, `unshare`, `chroot`**, endurecido | **sobe** | namespaces próprios de usuário, PID e rede; `Seccomp: 2`; `CapEff` zerado; sem `--no-sandbox` |

Com `--no-sandbox`, o Chromium sobe em qualquer configuração, mas o renderer compartilha os namespaces do processo principal: o único isolamento é o do próprio container.

O perfil padrão do Docker libera `clone` com flags de namespace, `unshare` e `setns` só para quem tem `CAP_SYS_ADMIN`, e `chroot` só com `CAP_SYS_CHROOT`. É isso que impede o sandbox de namespaces.

## Decisão

1. **Sandbox ligado por padrão.** O `BrowserAdapter` lança o Chromium com `chromium_sandbox=True`. Se o sandbox não puder ser criado, a execução falha com `BrowserSandboxError` e uma mensagem que aponta este ADR. Não há fallback automático para `--no-sandbox`.
2. **Desligar é explícito e auditável.** `--no-browser-sandbox` (ou `SECFORGE_BROWSER_SANDBOX=0`) imprime aviso e acrescenta uma limitação ao relatório.
3. **Perfil seccomp derivado e mínimo.** `deploy/seccomp/chromium.json` é o perfil padrão do Moby, versionado sem alterações em `deploy/seccomp/moby-default.json` com commit e sha256 fixados, mais **uma** regra que libera `chroot`, `clone` e `unshare`. `setns`, `mount`, `pivot_root`, `ptrace` e `bpf` continuam bloqueados. O arquivo é gerado por `scripts/seccomp_chromium.py`, e um teste garante que o derivado é exatamente a base mais essa regra.
4. **Execução recomendada do container:** usuário não-root (uid 10001), `--cap-drop ALL`, `no-new-privileges`, sistema de arquivos read-only com `tmpfs` para `/tmp` e o home, `--init` e o perfil acima. O `compose.yaml` aplica tudo isso.
5. **Imagem.** `Dockerfile` multi-stage com base fixada por digest, dependências instaladas pelo `uv.lock`, só o Chromium headless shell. O driver Node do Playwright exige `libatomic1` no Debian slim.
6. **CI** constrói a imagem e prova, a cada PR, que: a imagem roda como não-root; a sonda encontra o renderer isolado com o perfil; o laboratório pelo compose produz o FAIL esperado no modo vulnerável; e, sem o perfil, a execução falha fechada.

## Alternativas consideradas

- **`--no-sandbox` (padrão do Playwright):** funciona em qualquer lugar, mas remove a principal barreira contra conteúdo hostil. Rejeitado como padrão; fica disponível só como opt-out explícito.
- **`--cap-add SYS_ADMIN`:** libera o sandbox, mas concede ao container uma capability ampla (mount, entre outras). Rejeitado.
- **`seccomp=unconfined`:** libera o sandbox removendo o filtro do Docker inteiro. Usado só para diagnóstico no spike.
- **Binário `chrome-sandbox` setuid:** exige setuid na imagem e conflita com `no-new-privileges`. Rejeitado.
- **Isolamento extra (gVisor, Kata, VM):** mais forte, mas fora do alcance de "um `docker run` em qualquer máquina". Fica como opção para o modo endurecido (M7).

## Consequências

- Liberar `clone` e `unshare` permite criar user namespaces dentro do container, o que expõe mais superfície do kernel. É a mesma condição de um desktop Linux comum executando o Chromium e é o custo para ter o sandbox. O balanço é favorável: sem isso, o renderer roda sem nenhum isolamento próprio.
- Em hosts Linux com AppArmor restringindo user namespaces sem privilégio (Ubuntu 24.04 ou mais recente), o Chromium **fora** de container precisa de `kernel.apparmor_restrict_unprivileged_userns=0` ou de um perfil AppArmor; o job de testes do CI aplica o sysctl. **Dentro** do container com o perfil deste ADR, o sandbox subiu no runner Ubuntu 26.04 sem o sysctl (job de container do CI).
- Imagem de cerca de 1,4 GB (linux/arm64), dominada pelo Chromium e suas bibliotecas. Reduzir o tamanho fica para o M7.
- Bind mounts para relatórios precisam aceitar escrita do uid 10001 em hosts Linux.
- Verificado em linux/arm64 (Docker Desktop) e linux/amd64 (CI). Outros runtimes (Podman, rootless Docker) não foram testados.
