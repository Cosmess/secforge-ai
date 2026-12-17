# ADR-0019: Armazenamento de segredos na instalação local

- **Estado:** Aceito
- **Data:** 2026-12-15
- **Relaciona:** ADR-0004 (SQLite), ADR-0020 (persistência), SPEC §14.1, threat model T-05

## Contexto

A plataforma local precisa guardar credenciais de alvos (cookies de teste, tokens de API de staging) e, a partir do M4, chaves BYOK de provedores. A SPEC exige que segredos não fiquem em texto plano no banco, em logs, em relatórios nem em respostas da API, e que sejam cifrados em repouso. A instalação é um único container, sem KMS, Vault nem keyring do sistema operacional disponíveis.

## Decisão

1. **AES-256-GCM** (biblioteca `cryptography`, Apache-2.0/BSD) com uma chave de 32 bytes gerada na primeira abertura do banco, em `secret.key` no diretório de dados (modo 0600, criação exclusiva). A chave pode vir de outro caminho (por exemplo, um Docker secret), para ficar fora do volume do banco.
2. **Nonce aleatório de 12 bytes por gravação.** O nome da referência entra como dado associado (AAD): ciphertext copiado para outra referência não decifra.
3. **`key_id`** (prefixo de um hash da chave com domínio separado) é gravado com cada segredo. Banco restaurado com a chave errada falha com mensagem clara, sem tentar decifrar.
4. **A chave nunca é recriada silenciosamente.** Se já existe segredo no banco e a chave sumiu, abrir o banco é erro. Chave com permissão para grupo ou outros é recusada.
5. **Somente escrita pela API.** O repositório oferece `put_secret`, `delete_secret`, `list_secrets` (só metadados) e `resolve_secret`, que é usado apenas pelo executor no momento da interação. A auditoria registra a referência, nunca o valor.
6. **Limites:** segredo vazio é recusado e o tamanho máximo é 16 KiB.
7. **Segredo em uso não é apagado.** `list_secrets` informa `used_by`, os alvos que o referenciam. `delete_secret` recusa (409) enquanto houver algum, para que uma avaliação não descubra no meio da execução que a credencial sumiu. Trocar o valor continua permitido. Na UI, a tela Segredos usa campo de senha e descarta o valor assim que o envio termina.

## O que protege e o que não protege

- **Protege** cópias do banco e backups feitos sem a chave, e troca ou adulteração de ciphertext no banco.
- **Não protege** quem lê o volume inteiro (banco e chave juntos), a memória do processo ou um operador com shell no container. Para isso, a chave precisa ficar fora do volume (Docker secret) e o disco do host precisa ter criptografia.
- Não há rotação automática da chave. Rotacionar exige recifrar todos os segredos (pendência registrada).

## Alternativas consideradas

- **Arquivos em texto plano com modo 0600:** não atende "cifrado em repouso" e vaza em qualquer cópia de volume.
- **Keyring do sistema operacional:** indisponível em container headless.
- **Vault ou KMS:** adiciona serviço externo, o que contraria a instalação em um comando (ADR-0005).
- **Chave derivada de senha do operador a cada início:** mais forte, mas impede reinício sem interação. Fica como opção futura do modo endurecido.

## Consequências

- Backup do banco sem a chave preserva os metadados, mas os segredos se perdem. O backup (M3d) precisa documentar isso.
- A dependência `cryptography` entra no extra `server`.
