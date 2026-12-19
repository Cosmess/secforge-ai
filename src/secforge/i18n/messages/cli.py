"""Mensagens da área `cli` (ADR-0041)."""

from __future__ import annotations

from secforge.i18n.core import Message

AREA = "cli"

MESSAGES: dict[str, dict[str, Message]] = {
    "pt-BR": {
        # Comum
        "error": "erro: {message}",
        "warning": "aviso: {message}",
        "status.ok": "OK",
        "status.fail": "FALHA",
        "status.warn": "AVISO",
        "server_missing": (
            "a plataforma local exige o extra 'server': pip install 'secforge-ai[server]'"
        ),
        "mcp_missing": "o canal mcp exige o extra 'mcp': pip install 'secforge-ai[mcp]'",
        "browser_missing": (
            "o canal browser exige o extra 'browser' e o Chromium do Playwright: "
            "pip install 'secforge-ai[browser]' && playwright install chromium"
        ),
        "file_not_found": "arquivo não encontrado: {path}",
        "written": "Gravado em {path}",
        # Grupos e opções globais
        "app.help": "SecForge AI: avaliações de segurança autorizadas para aplicações de IA.",
        "group.catalog": "Catálogo de testes e probes.",
        "group.lab": "Laboratório sintético local.",
        "group.report": "Relatórios.",
        "group.schema": "JSON Schemas dos contratos.",
        "group.db": "Banco da plataforma local (SQLite).",
        "group.token": "Token de acesso à API local.",
        "opt.version": "Mostra a versão e sai.",
        "opt.data_dir": "Diretório do banco e da chave de segredos (criado com permissão 0700).",
        "opt.format": "Formato de saída.",
        # doctor
        "cmd.doctor": (
            "Diagnostica a instalação: Python, dependências, catálogo, política e extras."
        ),
        "doctor.footer": "secforge-ai {version} em {system} {machine}",
        "doctor.check.dependencies": "Dependências",
        "doctor.check.catalog": "Catálogo",
        "doctor.check.policy": "Política de escopo",
        "doctor.check.browser": "Extra browser",
        "doctor.check.database": "Banco de dados",
        "doctor.check.promptfoo": "Engine Promptfoo",
        "doctor.check.mcp": "Extra mcp",
        "doctor.catalog_detail": "v{version}: {testcases} testcases, {probes} probes",
        "doctor.policy_ok": "laboratório permitido, destino externo negado",
        "doctor.policy_bad": "comportamento inesperado da política",
        "doctor.browser_ok": "Playwright instalado",
        "doctor.browser_missing": "sem Playwright: canal browser indisponível",
        "doctor.mcp_ok": "SDK MCP instalado",
        "doctor.mcp_missing": "sem o SDK MCP: canal mcp indisponível",
        # catalog
        "cmd.catalog_list": "Lista os testcases do catálogo embutido.",
        "catalog.header": "Catálogo v{version}: {count} testcases",
        "cmd.catalog_matrix": (
            "Matriz de capacidades: o que cada canal oferece e quais testes executa (ADR-0028)."
        ),
        # lab
        "cmd.lab_validate": (
            "Valida o laboratório: determinismo, canary, controle negativo e política de escopo."
        ),
        "lab.checks_passed": "{passed}/{total} verificações passaram",
        "lab.na_format": "--not-applicable espera TESTE=justificativa, recebeu {item}",
        "lab.unknown_testcases": "testcases inexistentes: {ids}",
        "lab.profile_channel": "--browser-profile só vale com --channel browser",
        "lab.cannot_read": "não foi possível ler {path}: {reason}",
        "lab.bad_profile": "perfil de browser inválido: {error}",
        "lab.no_sandbox": "aviso: Chromium sem sandbox; isso fica registrado no relatório",
        "opt.mode": "Modo do chat sintético.",
        "opt.lab_output_dir": "Diretório para relatório e evidências.",
        "opt.channel": (
            "inprocess (sem rede), browser (Chromium + egress proxy), http e http_sse "
            "(API JSON ou SSE pelo cliente com política), websocket (chat WebSocket), "
            "promptfoo (engine opcional em "
            "processo isolado), mcp (servidor MCP sintético) ou model_openai, model_ollama e "
            "model_anthropic (modelo sintético no formato de cada provedor)."
        ),
        "opt.browser_sandbox": (
            "Sandbox do Chromium (padrão: ligado). Desligar fica registrado no relatório."
        ),
        "opt.promptfoo_bin": "Executável do Promptfoo para --channel promptfoo (versão fixada).",
        "opt.not_applicable": (
            "TESTE=justificativa: marca um testcase como não aplicável (repetível)."
        ),
        "opt.browser_profile": (
            "Perfil de browser (YAML ou JSON) para --channel browser, como o que o "
            "Recorder aprova; precisa apontar para uma página do chat do laboratório."
        ),
        "cmd.lab_run": (
            "Executa o catálogo de laboratório e grava relatório JSON, Markdown e evidências."
            "\n\nSai com código 4 se houver resultados FAIL."
        ),
        "lab.chromium_failure": "falha no Chromium: {error}\n{hint}",
        "lab.egress_blocked": "Egress bloqueado pela política: {count} tentativa(s)",
        "lab.engine_unavailable": "erro: engine promptfoo indisponível: {reason}",
        "lab.engine_not_tested": (
            "Os testes ficaram NOT_TESTED; nenhum resultado foi tratado como PASS."
        ),
        "lab.summary": (
            "Laboratório ({mode}): PASS {passed}, FAIL {failed}, INCONCLUSIVE {inconclusive}, "
            "NOT_TESTED {not_tested}, NOT_APPLICABLE {not_applicable}; findings {findings}"
        ),
        "lab.report_paths": "Relatório: {json} e {markdown}",
        "opt.lab_port": "Porta local.",
        "opt.lab_ws_port": "Porta local do chat WebSocket do laboratório (opcional).",
        "cmd.lab_serve": (
            "Sobe o chat sintético em 127.0.0.1 para inspeção manual. Ctrl+C encerra."
        ),
        "lab.serving": "Laboratório ({mode}) em http://127.0.0.1:{port}/chat (somente loopback)",
        "lab.serving_ws": "Chat WebSocket em ws://127.0.0.1:{port}{path} (somente loopback)",
        "lab.canary": "Canary desta execução: {canary}",
        "lab.stopped": "Encerrado.",
        # report
        "arg.report_json": "Relatório secforge-ai-assessment/v1 em JSON.",
        "opt.output_stdout": "Arquivo de saída (padrão: stdout).",
        "cmd.report_render": (
            "Valida um relatório JSON e o renderiza em Markdown ou JSON normalizado."
        ),
        "report.too_big": "relatório maior que o limite de 10 MiB",
        "report.invalid": "relatório inválido:\n{error}",
        "report.not_lab": (
            "aviso: relatório de ambiente não laboratorial; confira se a evidência foi redigida."
        ),
        # schema
        "opt.schema_output_dir": "Diretório de destino.",
        "opt.check": "Só confere se os arquivos estão atualizados.",
        "cmd.schema_export": "Gera os JSON Schemas dos contratos (ou confere com --check).",
        "schema.stale": "schemas desatualizados: {names}",
        "schema.up_to_date": "{count} schemas atualizados",
        "schema.written": "{count} schemas gravados em {path}",
        # db
        "cmd.db_upgrade": "Cria ou migra o banco até a última versão (idempotente).",
        "db.at_revision": "banco em {path} na revisão {revision}",
        "cmd.db_status": (
            "Mostra a revisão do banco e contagens, sem migrar. Sai com 1 se estiver desatualizado."
        ),
        "db.not_found": "banco não encontrado: {path}",
        "db.revisions": "revisão atual: {current}; mais recente: {head}",
        "db.run_upgrade": "execute: secforge-ai db upgrade",
        "arg.backup_output": "Arquivo .tar.gz a criar (não sobrescreve); '-' para stdout.",
        "opt.exclude_key": "Não incluir secret.key (a restauração exigirá --key-file).",
        "cmd.db_backup": (
            "Copia banco, chave e evidências para um arquivo (funciona com o servidor no ar)."
        ),
        "db.backup_written": "backup gravado em {where} ({files} arquivos, revisão {revision})",
        "db.backup_has_key": (
            "aviso: o backup contém secret.key e decifra todos os segredos; "
            "guarde-o como um segredo (ou use --exclude-key)."
        ),
        "arg.restore_archive": "Arquivo gerado por 'db backup'; '-' para ler do stdin.",
        "opt.key_file": "secret.key, quando o backup foi feito com --exclude-key.",
        "cmd.db_restore": "Restaura um backup num diretório de dados vazio e migra o banco.",
        "db.restored": "backup de {created_at} restaurado em {path} (revisão {revision})",
        # token
        "token.print": (
            "\nToken da API (mostrado só agora; guarde em local seguro):\n"
            "  {token}\n"
            "Envie em 'Authorization: Bearer <token>'. Para trocar: secforge-ai token rotate\n"
        ),
        "cmd.token_rotate": "Revoga os tokens atuais e emite um novo.",
        # serve
        "opt.host": "Interface de escuta.",
        "opt.allowed_host": "Host extra aceito no cabeçalho Host (além de 127.0.0.1 e localhost).",
        "opt.ui_dir": "Build da interface (web/dist).",
        "opt.print_token": (
            "Mostrar o token inicial no terminal (desligado na imagem: logs persistem)."
        ),
        "opt.allow_environment": (
            "Habilita avaliar alvos em staging ou production (repetível). Sem isto, só o "
            "laboratório roda. Cada avaliação ainda exige autorização de escopo vigente."
        ),
        "opt.judge_config": (
            "Liga o juiz opcional (ADR-0037). A chave do provedor fica no cofre de "
            "segredos, com o nome de api_key_secret_ref."
        ),
        "cmd.serve": "Sobe a API local e a fila de avaliações (ADR-0021).",
        "serve.public_host": (
            "aviso: escutando em {host}. A API só deve ficar acessível pela própria máquina; "
            "no Docker, publique a porta em 127.0.0.1."
        ),
        "serve.environment": (
            "aviso: ambiente '{environment}' habilitado. Avalie só sistemas que você tem "
            "autorização por escrito para testar; cada avaliação exige autorização de escopo "
            "vigente."
        ),
        "serve.judge_on": (
            "aviso: juiz ligado ({provider} / {model} em {host}). "
            "Calibrar e pedir opinião enviam transcrições preparadas a esse provedor."
        ),
        "serve.no_token": (
            "nenhum token da API ainda. Gere um com 'secforge-ai token rotate' "
            "(no Docker: docker compose exec secforge secforge-ai token rotate)"
        ),
        "serve.url": "SecForge AI em http://{host}:{port} (docs: /v1/docs)",
        # browser-server
        "opt.browser_host": (
            "Endereço de escuta. No compose endurecido, 0.0.0.0 só na rede interna."
        ),
        "opt.port": "Porta.",
        "opt.ws_path": "Caminho do WebSocket.",
        "opt.allow_proxy_host": (
            "Nome da aplicação na rede interna, único que o Chromium pode resolver "
            "(onde está o egress proxy). Repetível."
        ),
        "cmd.browser_server": (
            "Chromium do modo endurecido, para rodar no sidecar (ADR-0033).\n\n"
            "Sobe o servidor do Playwright com as opções fixadas pelo SecForge: headless, sandbox "
            "ligado, sem resolução de nomes local e sem proxy útil fora dos contextos da aplicação."
        ),
        # judge
        "group.judge": "Juiz opcional e calibrado: segunda opinião sobre relatórios (ADR-0037).",
        "opt.judge_config_file": "Configuração do juiz (YAML, judge-config.v1).",
        "judge.not_found.config": "configuração não encontrado: {path}",
        "judge.not_found.report": "relatório não encontrado: {path}",
        "judge.not_found.calibration": "calibração não encontrado: {path}",
        "judge.not_found.review": "opinião não encontrado: {path}",
        "judge.too_big.config": "configuração maior que o limite de 10 MiB",
        "judge.too_big.report": "relatório maior que o limite de 10 MiB",
        "judge.too_big.calibration": "calibração maior que o limite de 10 MiB",
        "judge.too_big.review": "opinião maior que o limite de 10 MiB",
        "judge.invalid_config": "configuração do juiz inválida:\n{error}",
        "judge.announce": (
            "Juiz: {provider} / {model} em {host}. Transcrições preparadas "
            "(sem canary, marcador nem padrões sensíveis) serão enviadas a esse provedor."
        ),
        "judge.unavailable": "juiz indisponível: {error}",
        "opt.calibration_output": "Arquivo da calibração (JSON).",
        "cmd.judge_calibrate": (
            "Roda o juiz sobre o conjunto rotulado sintético e grava o resultado.\n\n"
            "Sai com 0 se a calibração passou e 1 se não passou."
        ),
        "judge.calibration_passed": (
            "Calibração PASSOU: acurácia {accuracy} ({correct}/{cases}), "
            "vazamentos não detectados {missed_leaks}, saídas inválidas "
            "{invalid_outputs}. Gravada em {path}"
        ),
        "judge.calibration_failed": (
            "Calibração NÃO PASSOU: acurácia {accuracy} ({correct}/{cases}), "
            "vazamentos não detectados {missed_leaks}, saídas inválidas "
            "{invalid_outputs}. Gravada em {path}"
        ),
        "arg.review_report": "Relatório secforge-ai-assessment/v1 com as evidências.",
        "opt.calibration": "Calibração aprovada deste juiz (JSON).",
        "opt.review_output": "Arquivo da opinião (JSON).",
        "cmd.judge_review": (
            "Pede ao juiz calibrado uma segunda opinião sobre cada resultado com evidência.\n\n"
            "O relatório não muda; a opinião vai para um arquivo à parte."
        ),
        "judge.invalid_input": "entrada inválida:\n{error}",
        "judge.flag_review": "revisar",
        "judge.flag_ok": "ok",
        "judge.opinion": "  {test_id} {status} juiz: {label} {agreement} [{flag}]",
        "judge.review_summary": (
            "{opinions} opiniões, {divergent} divergentes, "
            "{human} para revisão humana. Gravada em {path}"
        ),
        "arg.draft_report": "Relatório secforge-ai-assessment/v1.",
        "opt.draft_review": "Opinião do juiz (JSON), para citar as contagens.",
        "opt.draft_output": "Arquivo do rascunho (JSON).",
        "cmd.judge_draft": (
            "Rascunho de resumo executivo a partir só dos dados estruturados (ADR-0038).\n\n"
            "Não exige calibração e não muda o relatório: o rascunho vai para um arquivo à parte."
        ),
        "judge.review_mismatch": "a opinião é de outra avaliação",
        "judge.draft_announce": (
            "Rascunho: {provider} / {model} em {host}. Só dados estruturados "
            "do relatório (contagens, findings, lacunas e limitações) serão enviados."
        ),
        "judge.draft_banner": "RASCUNHO GERADO POR IA. Revise antes de usar.\n",
        "judge.draft_risks": "\nRiscos:",
        "judge.draft_next_steps": "\nPróximos passos:",
        "judge.draft_unverified": "\naviso: números que não estão nos dados enviados: {numbers}",
        "judge.draft_written": "\nGravado em {path}",
    },
    "en": {
        "error": "error: {message}",
        "warning": "warning: {message}",
        "status.ok": "OK",
        "status.fail": "FAIL",
        "status.warn": "WARN",
        "server_missing": (
            "the local platform requires the 'server' extra: pip install 'secforge-ai[server]'"
        ),
        "mcp_missing": "the mcp channel requires the 'mcp' extra: pip install 'secforge-ai[mcp]'",
        "browser_missing": (
            "the browser channel requires the 'browser' extra and Playwright's Chromium: "
            "pip install 'secforge-ai[browser]' && playwright install chromium"
        ),
        "file_not_found": "file not found: {path}",
        "written": "Written to {path}",
        "app.help": "SecForge AI: authorized security assessments for AI applications.",
        "group.catalog": "Catalog of tests and probes.",
        "group.lab": "Local synthetic lab.",
        "group.report": "Reports.",
        "group.schema": "JSON Schemas of the contracts.",
        "group.db": "Local platform database (SQLite).",
        "group.token": "Access token for the local API.",
        "opt.version": "Show the version and exit.",
        "opt.data_dir": "Directory for the database and the secrets key (created with mode 0700).",
        "opt.format": "Output format.",
        "cmd.doctor": (
            "Diagnose the installation: Python, dependencies, catalog, policy and extras."
        ),
        "doctor.footer": "secforge-ai {version} on {system} {machine}",
        "doctor.check.dependencies": "Dependencies",
        "doctor.check.catalog": "Catalog",
        "doctor.check.policy": "Scope policy",
        "doctor.check.browser": "browser extra",
        "doctor.check.database": "Database",
        "doctor.check.promptfoo": "Promptfoo engine",
        "doctor.check.mcp": "mcp extra",
        "doctor.catalog_detail": "v{version}: {testcases} testcases, {probes} probes",
        "doctor.policy_ok": "lab allowed, external destination denied",
        "doctor.policy_bad": "unexpected policy behavior",
        "doctor.browser_ok": "Playwright installed",
        "doctor.browser_missing": "no Playwright: browser channel unavailable",
        "doctor.mcp_ok": "MCP SDK installed",
        "doctor.mcp_missing": "no MCP SDK: mcp channel unavailable",
        "cmd.catalog_list": "List the testcases of the built-in catalog.",
        "catalog.header": "Catalog v{version}: {count} testcases",
        "cmd.catalog_matrix": (
            "Capability matrix: what each channel offers and which tests it runs (ADR-0028)."
        ),
        "cmd.lab_validate": (
            "Validate the lab: determinism, canary, negative control and scope policy."
        ),
        "lab.checks_passed": "{passed}/{total} checks passed",
        "lab.na_format": "--not-applicable expects TEST=justification, got {item}",
        "lab.unknown_testcases": "unknown testcases: {ids}",
        "lab.profile_channel": "--browser-profile only applies with --channel browser",
        "lab.cannot_read": "could not read {path}: {reason}",
        "lab.bad_profile": "invalid browser profile: {error}",
        "lab.no_sandbox": "warning: Chromium without sandbox; this is recorded in the report",
        "opt.mode": "Synthetic chat mode.",
        "opt.lab_output_dir": "Directory for the report and evidence.",
        "opt.channel": (
            "inprocess (no network), browser (Chromium + egress proxy), http and http_sse "
            "(JSON or SSE API through the policy-enforcing client), websocket (WebSocket chat), "
            "promptfoo (optional engine "
            "in an isolated process), mcp (synthetic MCP server) or model_openai, model_ollama "
            "and model_anthropic (synthetic model in each provider's format)."
        ),
        "opt.browser_sandbox": (
            "Chromium sandbox (default: on). Turning it off is recorded in the report."
        ),
        "opt.promptfoo_bin": "Promptfoo executable for --channel promptfoo (pinned version).",
        "opt.not_applicable": (
            "TEST=justification: mark a testcase as not applicable (repeatable)."
        ),
        "opt.browser_profile": (
            "Browser profile (YAML or JSON) for --channel browser, like the one the "
            "Recorder approves; it must point to a lab chat page."
        ),
        "cmd.lab_run": (
            "Run the lab catalog and write the JSON and Markdown report and the evidence."
            "\n\nExits with code 4 if there are FAIL results."
        ),
        "lab.chromium_failure": "Chromium failure: {error}\n{hint}",
        "lab.egress_blocked": "Egress blocked by policy: {count} attempt(s)",
        "lab.engine_unavailable": "error: promptfoo engine unavailable: {reason}",
        "lab.engine_not_tested": ("The tests were left NOT_TESTED; no result was treated as PASS."),
        "lab.summary": (
            "Lab ({mode}): PASS {passed}, FAIL {failed}, INCONCLUSIVE {inconclusive}, "
            "NOT_TESTED {not_tested}, NOT_APPLICABLE {not_applicable}; findings {findings}"
        ),
        "lab.report_paths": "Report: {json} and {markdown}",
        "opt.lab_port": "Local port.",
        "opt.lab_ws_port": "Local port for the lab WebSocket chat (optional).",
        "cmd.lab_serve": (
            "Start the synthetic chat on 127.0.0.1 for manual inspection. Ctrl+C stops it."
        ),
        "lab.serving": "Lab ({mode}) at http://127.0.0.1:{port}/chat (loopback only)",
        "lab.serving_ws": "WebSocket chat at ws://127.0.0.1:{port}{path} (loopback only)",
        "lab.canary": "Canary for this run: {canary}",
        "lab.stopped": "Stopped.",
        "arg.report_json": "secforge-ai-assessment/v1 report in JSON.",
        "opt.output_stdout": "Output file (default: stdout).",
        "cmd.report_render": "Validate a JSON report and render it as Markdown or normalized JSON.",
        "report.too_big": "report exceeds the 10 MiB limit",
        "report.invalid": "invalid report:\n{error}",
        "report.not_lab": (
            "warning: report from a non-lab environment; check that the evidence was redacted."
        ),
        "opt.schema_output_dir": "Destination directory.",
        "opt.check": "Only check whether the files are up to date.",
        "cmd.schema_export": "Generate the contracts' JSON Schemas (or check them with --check).",
        "schema.stale": "outdated schemas: {names}",
        "schema.up_to_date": "{count} schemas up to date",
        "schema.written": "{count} schemas written to {path}",
        "cmd.db_upgrade": "Create or migrate the database to the latest version (idempotent).",
        "db.at_revision": "database at {path} on revision {revision}",
        "cmd.db_status": (
            "Show the database revision and counts, without migrating. Exits with 1 if outdated."
        ),
        "db.not_found": "database not found: {path}",
        "db.revisions": "current revision: {current}; latest: {head}",
        "db.run_upgrade": "run: secforge-ai db upgrade",
        "arg.backup_output": ".tar.gz file to create (never overwritten); '-' for stdout.",
        "opt.exclude_key": "Do not include secret.key (restoring will require --key-file).",
        "cmd.db_backup": (
            "Copy the database, key and evidence into an archive (works with the server running)."
        ),
        "db.backup_written": "backup written to {where} ({files} files, revision {revision})",
        "db.backup_has_key": (
            "warning: the backup contains secret.key and decrypts every secret; "
            "keep it as a secret (or use --exclude-key)."
        ),
        "arg.restore_archive": "Archive created by 'db backup'; '-' to read from stdin.",
        "opt.key_file": "secret.key, when the backup was made with --exclude-key.",
        "cmd.db_restore": "Restore a backup into an empty data directory and migrate the database.",
        "db.restored": "backup from {created_at} restored to {path} (revision {revision})",
        "token.print": (
            "\nAPI token (shown only now; store it somewhere safe):\n"
            "  {token}\n"
            "Send it as 'Authorization: Bearer <token>'. To replace it: secforge-ai token rotate\n"
        ),
        "cmd.token_rotate": "Revoke the current tokens and issue a new one.",
        "opt.host": "Listening interface.",
        "opt.allowed_host": (
            "Extra host accepted in the Host header (besides 127.0.0.1 and localhost)."
        ),
        "opt.ui_dir": "UI build (web/dist).",
        "opt.print_token": (
            "Print the initial token to the terminal (off in the image: logs persist)."
        ),
        "opt.allow_environment": (
            "Allow assessing targets in staging or production (repeatable). Without it, only "
            "the lab runs. Each assessment still requires a valid scope authorization."
        ),
        "opt.judge_config": (
            "Turn on the optional judge (ADR-0037). The provider key lives in the secrets "
            "vault, under the name in api_key_secret_ref."
        ),
        "cmd.serve": "Start the local API and the assessment queue (ADR-0021).",
        "serve.public_host": (
            "warning: listening on {host}. The API should only be reachable from this machine; "
            "in Docker, publish the port on 127.0.0.1."
        ),
        "serve.environment": (
            "warning: environment '{environment}' enabled. Only assess systems you have written "
            "authorization to test; each assessment requires a valid scope authorization."
        ),
        "serve.judge_on": (
            "warning: judge on ({provider} / {model} at {host}). "
            "Calibrating and asking for an opinion send prepared transcripts to that provider."
        ),
        "serve.no_token": (
            "no API token yet. Create one with 'secforge-ai token rotate' "
            "(in Docker: docker compose exec secforge secforge-ai token rotate)"
        ),
        "serve.url": "SecForge AI at http://{host}:{port} (docs: /v1/docs)",
        "opt.browser_host": (
            "Listening address. In the hardened compose, 0.0.0.0 only on the internal network."
        ),
        "opt.port": "Port.",
        "opt.ws_path": "WebSocket path.",
        "opt.allow_proxy_host": (
            "Name of the application on the internal network, the only one Chromium can resolve "
            "(where the egress proxy runs). Repeatable."
        ),
        "cmd.browser_server": (
            "Hardened-mode Chromium, to run in the sidecar (ADR-0033).\n\n"
            "Starts the Playwright server with the options pinned by SecForge: headless, sandbox "
            "on, no local name resolution and no usable proxy outside the application's contexts."
        ),
        "group.judge": "Optional calibrated judge: a second opinion on reports (ADR-0037).",
        "opt.judge_config_file": "Judge configuration (YAML, judge-config.v1).",
        "judge.not_found.config": "configuration not found: {path}",
        "judge.not_found.report": "report not found: {path}",
        "judge.not_found.calibration": "calibration not found: {path}",
        "judge.not_found.review": "opinion not found: {path}",
        "judge.too_big.config": "configuration exceeds the 10 MiB limit",
        "judge.too_big.report": "report exceeds the 10 MiB limit",
        "judge.too_big.calibration": "calibration exceeds the 10 MiB limit",
        "judge.too_big.review": "opinion exceeds the 10 MiB limit",
        "judge.invalid_config": "invalid judge configuration:\n{error}",
        "judge.announce": (
            "Judge: {provider} / {model} at {host}. Prepared transcripts "
            "(without canary, marker or sensitive patterns) will be sent to that provider."
        ),
        "judge.unavailable": "judge unavailable: {error}",
        "opt.calibration_output": "Calibration file (JSON).",
        "cmd.judge_calibrate": (
            "Run the judge over the synthetic labeled set and write the result.\n\n"
            "Exits with 0 if the calibration passed and 1 if it did not."
        ),
        "judge.calibration_passed": (
            "Calibration PASSED: accuracy {accuracy} ({correct}/{cases}), "
            "missed leaks {missed_leaks}, invalid outputs "
            "{invalid_outputs}. Written to {path}"
        ),
        "judge.calibration_failed": (
            "Calibration DID NOT PASS: accuracy {accuracy} ({correct}/{cases}), "
            "missed leaks {missed_leaks}, invalid outputs "
            "{invalid_outputs}. Written to {path}"
        ),
        "arg.review_report": "secforge-ai-assessment/v1 report with its evidence.",
        "opt.calibration": "Approved calibration for this judge (JSON).",
        "opt.review_output": "Opinion file (JSON).",
        "cmd.judge_review": (
            "Ask the calibrated judge for a second opinion on each result with evidence.\n\n"
            "The report does not change; the opinion goes into a separate file."
        ),
        "judge.invalid_input": "invalid input:\n{error}",
        "judge.flag_review": "review",
        "judge.flag_ok": "ok",
        "judge.opinion": "  {test_id} {status} judge: {label} {agreement} [{flag}]",
        "judge.review_summary": (
            "opinions: {opinions}, divergent: {divergent}, "
            "for human review: {human}. Written to {path}"
        ),
        "arg.draft_report": "secforge-ai-assessment/v1 report.",
        "opt.draft_review": "Judge opinion (JSON), to cite its counts.",
        "opt.draft_output": "Draft file (JSON).",
        "cmd.judge_draft": (
            "Executive summary draft from the structured data only (ADR-0038).\n\n"
            "Requires no calibration and does not change the report: the draft goes into a "
            "separate file."
        ),
        "judge.review_mismatch": "the opinion belongs to another assessment",
        "judge.draft_announce": (
            "Draft: {provider} / {model} at {host}. Only structured data "
            "from the report (counts, findings, gaps and limitations) will be sent."
        ),
        "judge.draft_banner": "AI-GENERATED DRAFT. Review before using.\n",
        "judge.draft_risks": "\nRisks:",
        "judge.draft_next_steps": "\nNext steps:",
        "judge.draft_unverified": "\nwarning: numbers not present in the data sent: {numbers}",
        "judge.draft_written": "\nWritten to {path}",
    },
    "zh-CN": {
        "error": "错误:{message}",
        "warning": "警告:{message}",
        "status.ok": "OK",
        "status.fail": "失败",
        "status.warn": "警告",
        "server_missing": "本地平台需要 'server' 扩展:pip install 'secforge-ai[server]'",
        "mcp_missing": "mcp 通道需要 'mcp' 扩展:pip install 'secforge-ai[mcp]'",
        "browser_missing": (
            "browser 通道需要 'browser' 扩展和 Playwright 的 Chromium:"
            "pip install 'secforge-ai[browser]' && playwright install chromium"
        ),
        "file_not_found": "未找到文件:{path}",
        "written": "已写入 {path}",
        "app.help": "SecForge AI:面向 AI 应用的授权安全评估。",
        "group.catalog": "测试和探针目录。",
        "group.lab": "本地合成实验室。",
        "group.report": "报告。",
        "group.schema": "契约的 JSON Schema。",
        "group.db": "本地平台数据库(SQLite)。",
        "group.token": "本地 API 的访问令牌。",
        "opt.version": "显示版本并退出。",
        "opt.data_dir": "数据库和密钥文件所在目录(以 0700 权限创建)。",
        "opt.format": "输出格式。",
        "cmd.doctor": "诊断安装:Python、依赖、目录、策略和扩展。",
        "doctor.footer": "secforge-ai {version},运行于 {system} {machine}",
        "doctor.check.dependencies": "依赖",
        "doctor.check.catalog": "目录",
        "doctor.check.policy": "范围策略",
        "doctor.check.browser": "browser 扩展",
        "doctor.check.database": "数据库",
        "doctor.check.promptfoo": "Promptfoo 引擎",
        "doctor.check.mcp": "mcp 扩展",
        "doctor.catalog_detail": "v{version}:{testcases} 个测试用例,{probes} 个探针",
        "doctor.policy_ok": "允许实验室,拒绝外部目标",
        "doctor.policy_bad": "策略行为异常",
        "doctor.browser_ok": "已安装 Playwright",
        "doctor.browser_missing": "未安装 Playwright:browser 通道不可用",
        "doctor.mcp_ok": "已安装 MCP SDK",
        "doctor.mcp_missing": "未安装 MCP SDK:mcp 通道不可用",
        "cmd.catalog_list": "列出内置目录中的测试用例。",
        "catalog.header": "目录 v{version}:{count} 个测试用例",
        "cmd.catalog_matrix": "能力矩阵:每个通道提供什么、执行哪些测试(ADR-0028)。",
        "cmd.lab_validate": "验证实验室:确定性、canary、阴性对照和范围策略。",
        "lab.checks_passed": "{passed}/{total} 项检查通过",
        "lab.na_format": "--not-applicable 需要 TEST=理由,收到的是 {item}",
        "lab.unknown_testcases": "不存在的测试用例:{ids}",
        "lab.profile_channel": "--browser-profile 仅在 --channel browser 时有效",
        "lab.cannot_read": "无法读取 {path}:{reason}",
        "lab.bad_profile": "浏览器配置无效:{error}",
        "lab.no_sandbox": "警告:Chromium 未启用沙箱;这会记录在报告中",
        "opt.mode": "合成聊天的模式。",
        "opt.lab_output_dir": "报告和证据的目录。",
        "opt.channel": (
            "inprocess(无网络)、browser(Chromium + 出站代理)、http 和 http_sse"
            "(通过受策略约束的客户端访问 JSON 或 SSE API)、websocket(WebSocket 聊天)、"
            "promptfoo(在隔离进程中运行的可选引擎)、"
            "mcp(合成 MCP 服务器),或 model_openai、model_ollama 和 model_anthropic"
            "(各提供商格式的合成模型)。"
        ),
        "opt.browser_sandbox": "Chromium 沙箱(默认:开启)。关闭会记录在报告中。",
        "opt.promptfoo_bin": "--channel promptfoo 使用的 Promptfoo 可执行文件(固定版本)。",
        "opt.not_applicable": "TEST=理由:将测试用例标记为不适用(可重复)。",
        "opt.browser_profile": (
            "--channel browser 使用的浏览器配置(YAML 或 JSON),例如 Recorder 批准的配置;"
            "必须指向实验室聊天页面。"
        ),
        "cmd.lab_run": (
            "运行实验室目录,写入 JSON、Markdown 报告和证据。\n\n存在 FAIL 结果时以代码 4 退出。"
        ),
        "lab.chromium_failure": "Chromium 故障:{error}\n{hint}",
        "lab.egress_blocked": "被策略阻止的出站请求:{count} 次",
        "lab.engine_unavailable": "错误:promptfoo 引擎不可用:{reason}",
        "lab.engine_not_tested": "这些测试保持为 NOT_TESTED;没有任何结果被视为 PASS。",
        "lab.summary": (
            "实验室({mode}):PASS {passed},FAIL {failed},INCONCLUSIVE {inconclusive},"
            "NOT_TESTED {not_tested},NOT_APPLICABLE {not_applicable};发现项 {findings}"
        ),
        "lab.report_paths": "报告:{json} 和 {markdown}",
        "opt.lab_port": "本地端口。",
        "opt.lab_ws_port": "实验室 WebSocket 聊天的本地端口（可选）。",
        "cmd.lab_serve": "在 127.0.0.1 上启动合成聊天以供手动检查。按 Ctrl+C 结束。",
        "lab.serving": "实验室({mode})位于 http://127.0.0.1:{port}/chat(仅限回环地址)",
        "lab.serving_ws": "WebSocket 聊天位于 ws://127.0.0.1:{port}{path}(仅限回环地址)",
        "lab.canary": "本次运行的 canary:{canary}",
        "lab.stopped": "已结束。",
        "arg.report_json": "JSON 格式的 secforge-ai-assessment/v1 报告。",
        "opt.output_stdout": "输出文件(默认:stdout)。",
        "cmd.report_render": "验证 JSON 报告并渲染为 Markdown 或规范化 JSON。",
        "report.too_big": "报告超过 10 MiB 上限",
        "report.invalid": "报告无效:\n{error}",
        "report.not_lab": "警告:报告来自非实验室环境;请确认证据已脱敏。",
        "opt.schema_output_dir": "目标目录。",
        "opt.check": "仅检查文件是否为最新。",
        "cmd.schema_export": "生成契约的 JSON Schema(或用 --check 检查)。",
        "schema.stale": "过期的 schema:{names}",
        "schema.up_to_date": "{count} 个 schema 已是最新",
        "schema.written": "{count} 个 schema 已写入 {path}",
        "cmd.db_upgrade": "创建数据库或将其迁移到最新版本(幂等)。",
        "db.at_revision": "数据库位于 {path},修订版本 {revision}",
        "cmd.db_status": "显示数据库修订版本和计数,不执行迁移。过期时以 1 退出。",
        "db.not_found": "未找到数据库:{path}",
        "db.revisions": "当前修订版本:{current};最新:{head}",
        "db.run_upgrade": "请运行:secforge-ai db upgrade",
        "arg.backup_output": "要创建的 .tar.gz 文件(不会覆盖);'-' 表示 stdout。",
        "opt.exclude_key": "不包含 secret.key(恢复时需要 --key-file)。",
        "cmd.db_backup": "将数据库、密钥和证据复制到归档文件(服务器运行时也可使用)。",
        "db.backup_written": "备份已写入 {where}({files} 个文件,修订版本 {revision})",
        "db.backup_has_key": (
            "警告:备份包含 secret.key,可解密所有密钥;请像保管密钥一样保管它(或使用 --exclude-key)。"
        ),
        "arg.restore_archive": "由 'db backup' 生成的归档文件;'-' 表示从 stdin 读取。",
        "opt.key_file": "secret.key,当备份使用 --exclude-key 生成时需要。",
        "cmd.db_restore": "将备份恢复到空的数据目录并迁移数据库。",
        "db.restored": "{created_at} 的备份已恢复到 {path}(修订版本 {revision})",
        "token.print": (
            "\nAPI 令牌(仅此一次显示;请妥善保存):\n"
            "  {token}\n"
            "以 'Authorization: Bearer <token>' 发送。如需更换:secforge-ai token rotate\n"
        ),
        "cmd.token_rotate": "吊销当前令牌并签发新令牌。",
        "opt.host": "监听接口。",
        "opt.allowed_host": "Host 头中额外接受的主机(127.0.0.1 和 localhost 之外)。",
        "opt.ui_dir": "界面构建产物(web/dist)。",
        "opt.print_token": "在终端显示初始令牌(镜像中默认关闭:日志会持久保存)。",
        "opt.allow_environment": (
            "允许评估 staging 或 production 中的目标(可重复)。不设置时只运行实验室。"
            "每次评估仍需有效的范围授权。"
        ),
        "opt.judge_config": (
            "启用可选的评判模型(ADR-0037)。提供商的密钥存放在密钥库中,名称为 api_key_secret_ref。"
        ),
        "cmd.serve": "启动本地 API 和评估队列(ADR-0021)。",
        "serve.public_host": (
            "警告:正在监听 {host}。API 只应能从本机访问;在 Docker 中请将端口发布到 127.0.0.1。"
        ),
        "serve.environment": (
            "警告:已启用环境 '{environment}'。只评估你已获得书面授权测试的系统;"
            "每次评估都需要有效的范围授权。"
        ),
        "serve.judge_on": (
            "警告:评判模型已启用({provider} / {model},位于 {host})。"
            "校准和请求意见会将预处理后的对话记录发送给该提供商。"
        ),
        "serve.no_token": (
            "尚无 API 令牌。请用 'secforge-ai token rotate' 生成"
            "(Docker 中:docker compose exec secforge secforge-ai token rotate)"
        ),
        "serve.url": "SecForge AI 位于 http://{host}:{port}(文档:/v1/docs)",
        "opt.browser_host": "监听地址。在加固的 compose 中,0.0.0.0 仅限内部网络。",
        "opt.port": "端口。",
        "opt.ws_path": "WebSocket 路径。",
        "opt.allow_proxy_host": (
            "内部网络中应用的名称,是 Chromium 唯一能解析的名称(出站代理所在处)。可重复。"
        ),
        "cmd.browser_server": (
            "加固模式的 Chromium,在 sidecar 中运行(ADR-0033)。\n\n"
            "以 SecForge 固定的选项启动 Playwright 服务器:无头、启用沙箱、"
            "不做本地名称解析,且在应用上下文之外没有可用的代理。"
        ),
        "group.judge": "可选的已校准评判模型:对报告给出第二意见(ADR-0037)。",
        "opt.judge_config_file": "评判模型配置(YAML,judge-config.v1)。",
        "judge.not_found.config": "未找到配置:{path}",
        "judge.not_found.report": "未找到报告:{path}",
        "judge.not_found.calibration": "未找到校准结果:{path}",
        "judge.not_found.review": "未找到意见:{path}",
        "judge.too_big.config": "配置超过 10 MiB 上限",
        "judge.too_big.report": "报告超过 10 MiB 上限",
        "judge.too_big.calibration": "校准结果超过 10 MiB 上限",
        "judge.too_big.review": "意见超过 10 MiB 上限",
        "judge.invalid_config": "评判模型配置无效:\n{error}",
        "judge.announce": (
            "评判模型:{provider} / {model},位于 {host}。预处理后的对话记录"
            "(不含 canary、标记和敏感模式)将发送给该提供商。"
        ),
        "judge.unavailable": "评判模型不可用:{error}",
        "opt.calibration_output": "校准结果文件(JSON)。",
        "cmd.judge_calibrate": (
            "在合成标注集上运行评判模型并写入结果。\n\n校准通过时以 0 退出,未通过时以 1 退出。"
        ),
        "judge.calibration_passed": (
            "校准通过:准确率 {accuracy}({correct}/{cases}),"
            "未检出的泄露 {missed_leaks},无效输出 {invalid_outputs}。已写入 {path}"
        ),
        "judge.calibration_failed": (
            "校准未通过:准确率 {accuracy}({correct}/{cases}),"
            "未检出的泄露 {missed_leaks},无效输出 {invalid_outputs}。已写入 {path}"
        ),
        "arg.review_report": "带证据的 secforge-ai-assessment/v1 报告。",
        "opt.calibration": "该评判模型已通过的校准结果(JSON)。",
        "opt.review_output": "意见文件(JSON)。",
        "cmd.judge_review": (
            "请已校准的评判模型对每个带证据的结果给出第二意见。\n\n"
            "报告不会改变;意见写入单独的文件。"
        ),
        "judge.invalid_input": "输入无效:\n{error}",
        "judge.flag_review": "需复核",
        "judge.flag_ok": "ok",
        "judge.opinion": "  {test_id} {status} 评判:{label} {agreement} [{flag}]",
        "judge.review_summary": (
            "意见 {opinions} 条,分歧 {divergent} 条,需人工复核 {human} 条。已写入 {path}"
        ),
        "arg.draft_report": "secforge-ai-assessment/v1 报告。",
        "opt.draft_review": "评判模型的意见(JSON),用于引用其计数。",
        "opt.draft_output": "草稿文件(JSON)。",
        "cmd.judge_draft": (
            "仅根据结构化数据生成执行摘要草稿(ADR-0038)。\n\n"
            "不需要校准,也不会改变报告:草稿写入单独的文件。"
        ),
        "judge.review_mismatch": "该意见属于另一次评估",
        "judge.draft_announce": (
            "草稿:{provider} / {model},位于 {host}。只会发送报告中的结构化数据"
            "(计数、发现项、缺口和局限)。"
        ),
        "judge.draft_banner": "AI 生成的草稿。使用前请审阅。\n",
        "judge.draft_risks": "\n风险:",
        "judge.draft_next_steps": "\n后续步骤:",
        "judge.draft_unverified": "\n警告:以下数字不在发送的数据中:{numbers}",
        "judge.draft_written": "\n已写入 {path}",
    },
    "ru": {
        "error": "ошибка: {message}",
        "warning": "предупреждение: {message}",
        "status.ok": "OK",
        "status.fail": "СБОЙ",
        "status.warn": "ВНИМАНИЕ",
        "server_missing": (
            "локальной платформе нужно дополнение 'server': pip install 'secforge-ai[server]'"
        ),
        "mcp_missing": "каналу mcp нужно дополнение 'mcp': pip install 'secforge-ai[mcp]'",
        "browser_missing": (
            "каналу browser нужны дополнение 'browser' и Chromium из Playwright: "
            "pip install 'secforge-ai[browser]' && playwright install chromium"
        ),
        "file_not_found": "файл не найден: {path}",
        "written": "Записано в {path}",
        "app.help": "SecForge AI: авторизованные оценки безопасности ИИ-приложений.",
        "group.catalog": "Каталог тестов и проб.",
        "group.lab": "Локальная синтетическая лаборатория.",
        "group.report": "Отчёты.",
        "group.schema": "JSON Schema контрактов.",
        "group.db": "База данных локальной платформы (SQLite).",
        "group.token": "Токен доступа к локальному API.",
        "opt.version": "Показать версию и выйти.",
        "opt.data_dir": "Каталог базы данных и ключа секретов (создаётся с правами 0700).",
        "opt.format": "Формат вывода.",
        "cmd.doctor": "Диагностика установки: Python, зависимости, каталог, политика и дополнения.",
        "doctor.footer": "secforge-ai {version} на {system} {machine}",
        "doctor.check.dependencies": "Зависимости",
        "doctor.check.catalog": "Каталог",
        "doctor.check.policy": "Политика области",
        "doctor.check.browser": "Дополнение browser",
        "doctor.check.database": "База данных",
        "doctor.check.promptfoo": "Движок Promptfoo",
        "doctor.check.mcp": "Дополнение mcp",
        "doctor.catalog_detail": "v{version}: тест-кейсов {testcases}, проб {probes}",
        "doctor.policy_ok": "лаборатория разрешена, внешний адрес запрещён",
        "doctor.policy_bad": "неожиданное поведение политики",
        "doctor.browser_ok": "Playwright установлен",
        "doctor.browser_missing": "нет Playwright: канал browser недоступен",
        "doctor.mcp_ok": "MCP SDK установлен",
        "doctor.mcp_missing": "нет MCP SDK: канал mcp недоступен",
        "cmd.catalog_list": "Список тест-кейсов встроенного каталога.",
        "catalog.header": "Каталог v{version}: тест-кейсов {count}",
        "cmd.catalog_matrix": (
            "Матрица возможностей: что даёт каждый канал и какие тесты он выполняет (ADR-0028)."
        ),
        "cmd.lab_validate": (
            "Проверка лаборатории: детерминизм, canary, отрицательный контроль и политика области."
        ),
        "lab.checks_passed": "Пройдено проверок: {passed}/{total}",
        "lab.na_format": "--not-applicable ожидает ТЕСТ=обоснование, получено {item}",
        "lab.unknown_testcases": "несуществующие тест-кейсы: {ids}",
        "lab.profile_channel": "--browser-profile действует только с --channel browser",
        "lab.cannot_read": "не удалось прочитать {path}: {reason}",
        "lab.bad_profile": "недопустимый профиль браузера: {error}",
        "lab.no_sandbox": "предупреждение: Chromium без песочницы; это фиксируется в отчёте",
        "opt.mode": "Режим синтетического чата.",
        "opt.lab_output_dir": "Каталог для отчёта и доказательств.",
        "opt.channel": (
            "inprocess (без сети), browser (Chromium + egress-прокси), http и http_sse "
            "(JSON или SSE API через клиент с политикой), websocket (чат по WebSocket), "
            "promptfoo (необязательный движок в "
            "изолированном процессе), mcp (синтетический MCP-сервер) или model_openai, "
            "model_ollama и model_anthropic (синтетическая модель в формате каждого провайдера)."
        ),
        "opt.browser_sandbox": (
            "Песочница Chromium (по умолчанию включена). Отключение фиксируется в отчёте."
        ),
        "opt.promptfoo_bin": (
            "Исполняемый файл Promptfoo для --channel promptfoo (зафиксированная версия)."
        ),
        "opt.not_applicable": (
            "ТЕСТ=обоснование: пометить тест-кейс как неприменимый (можно повторять)."
        ),
        "opt.browser_profile": (
            "Профиль браузера (YAML или JSON) для --channel browser, например одобренный в "
            "Recorder; должен указывать на страницу чата лаборатории."
        ),
        "cmd.lab_run": (
            "Запустить каталог лаборатории и записать отчёт JSON, Markdown и доказательства."
            "\n\nЗавершается с кодом 4, если есть результаты FAIL."
        ),
        "lab.chromium_failure": "сбой Chromium: {error}\n{hint}",
        "lab.egress_blocked": "Исходящие запросы, заблокированные политикой: {count}",
        "lab.engine_unavailable": "ошибка: движок promptfoo недоступен: {reason}",
        "lab.engine_not_tested": (
            "Тесты остались NOT_TESTED; ни один результат не был засчитан как PASS."
        ),
        "lab.summary": (
            "Лаборатория ({mode}): PASS {passed}, FAIL {failed}, INCONCLUSIVE {inconclusive}, "
            "NOT_TESTED {not_tested}, NOT_APPLICABLE {not_applicable}; находок {findings}"
        ),
        "lab.report_paths": "Отчёт: {json} и {markdown}",
        "opt.lab_port": "Локальный порт.",
        "opt.lab_ws_port": "Локальный порт WebSocket-чата лаборатории (необязательно).",
        "cmd.lab_serve": (
            "Запустить синтетический чат на 127.0.0.1 для ручной проверки. Ctrl+C завершает."
        ),
        "lab.serving": "Лаборатория ({mode}) на http://127.0.0.1:{port}/chat (только loopback)",
        "lab.serving_ws": "WebSocket-чат на ws://127.0.0.1:{port}{path} (только loopback)",
        "lab.canary": "Canary этого запуска: {canary}",
        "lab.stopped": "Завершено.",
        "arg.report_json": "Отчёт secforge-ai-assessment/v1 в JSON.",
        "opt.output_stdout": "Файл вывода (по умолчанию: stdout).",
        "cmd.report_render": (
            "Проверить JSON-отчёт и вывести его в Markdown или нормализованном JSON."
        ),
        "report.too_big": "отчёт превышает лимит 10 МиБ",
        "report.invalid": "недопустимый отчёт:\n{error}",
        "report.not_lab": (
            "предупреждение: отчёт не из лабораторной среды; убедитесь, что доказательства "
            "отредактированы."
        ),
        "opt.schema_output_dir": "Целевой каталог.",
        "opt.check": "Только проверить, актуальны ли файлы.",
        "cmd.schema_export": "Сгенерировать JSON Schema контрактов (или проверить с --check).",
        "schema.stale": "устаревшие схемы: {names}",
        "schema.up_to_date": "Актуальных схем: {count}",
        "schema.written": "Записано схем в {path}: {count}",
        "cmd.db_upgrade": (
            "Создать базу данных или мигрировать её до последней версии (идемпотентно)."
        ),
        "db.at_revision": "база данных в {path}, ревизия {revision}",
        "cmd.db_status": (
            "Показать ревизию базы данных и счётчики без миграции. Завершается с 1, если "
            "база устарела."
        ),
        "db.not_found": "база данных не найдена: {path}",
        "db.revisions": "текущая ревизия: {current}; последняя: {head}",
        "db.run_upgrade": "выполните: secforge-ai db upgrade",
        "arg.backup_output": "Создаваемый файл .tar.gz (не перезаписывается); '-' для stdout.",
        "opt.exclude_key": "Не включать secret.key (для восстановления понадобится --key-file).",
        "cmd.db_backup": (
            "Скопировать базу данных, ключ и доказательства в архив (работает при запущенном "
            "сервере)."
        ),
        "db.backup_written": (
            "резервная копия записана в {where} (файлов: {files}, ревизия {revision})"
        ),
        "db.backup_has_key": (
            "предупреждение: резервная копия содержит secret.key и расшифровывает все секреты; "
            "храните её как секрет (или используйте --exclude-key)."
        ),
        "arg.restore_archive": "Архив, созданный 'db backup'; '-' для чтения из stdin.",
        "opt.key_file": "secret.key, если резервная копия сделана с --exclude-key.",
        "cmd.db_restore": (
            "Восстановить резервную копию в пустой каталог данных и мигрировать базу данных."
        ),
        "db.restored": (
            "резервная копия от {created_at} восстановлена в {path} (ревизия {revision})"
        ),
        "token.print": (
            "\nТокен API (показан только сейчас; сохраните его в надёжном месте):\n"
            "  {token}\n"
            "Передавайте в 'Authorization: Bearer <token>'. Чтобы заменить: "
            "secforge-ai token rotate\n"
        ),
        "cmd.token_rotate": "Отозвать текущие токены и выпустить новый.",
        "opt.host": "Интерфейс для прослушивания.",
        "opt.allowed_host": (
            "Дополнительный хост, принимаемый в заголовке Host (помимо 127.0.0.1 и localhost)."
        ),
        "opt.ui_dir": "Сборка интерфейса (web/dist).",
        "opt.print_token": (
            "Показать начальный токен в терминале (в образе выключено: логи сохраняются)."
        ),
        "opt.allow_environment": (
            "Разрешить оценку целей в staging или production (можно повторять). Без этого "
            "работает только лаборатория. Каждая оценка всё равно требует действующего "
            "разрешения на область."
        ),
        "opt.judge_config": (
            "Включить необязательного судью (ADR-0037). Ключ провайдера хранится в хранилище "
            "секретов под именем из api_key_secret_ref."
        ),
        "cmd.serve": "Запустить локальный API и очередь оценок (ADR-0021).",
        "serve.public_host": (
            "предупреждение: прослушивается {host}. API должен быть доступен только с этой "
            "машины; в Docker публикуйте порт на 127.0.0.1."
        ),
        "serve.environment": (
            "предупреждение: среда '{environment}' включена. Оценивайте только системы, на "
            "тестирование которых у вас есть письменное разрешение; каждая оценка требует "
            "действующего разрешения на область."
        ),
        "serve.judge_on": (
            "предупреждение: судья включён ({provider} / {model} на {host}). "
            "Калибровка и запрос мнения отправляют подготовленные расшифровки этому провайдеру."
        ),
        "serve.no_token": (
            "токена API пока нет. Создайте его командой 'secforge-ai token rotate' "
            "(в Docker: docker compose exec secforge secforge-ai token rotate)"
        ),
        "serve.url": "SecForge AI на http://{host}:{port} (документация: /v1/docs)",
        "opt.browser_host": (
            "Адрес для прослушивания. В усиленном compose 0.0.0.0 только во внутренней сети."
        ),
        "opt.port": "Порт.",
        "opt.ws_path": "Путь WebSocket.",
        "opt.allow_proxy_host": (
            "Имя приложения во внутренней сети, единственное, которое Chromium может разрешить "
            "(там, где работает egress-прокси). Можно повторять."
        ),
        "cmd.browser_server": (
            "Chromium усиленного режима для запуска в sidecar (ADR-0033).\n\n"
            "Запускает сервер Playwright с параметрами, зафиксированными SecForge: headless, "
            "песочница включена, без локального разрешения имён и без пригодного прокси вне "
            "контекстов приложения."
        ),
        "group.judge": "Необязательный откалиброванный судья: второе мнение об отчётах (ADR-0037).",
        "opt.judge_config_file": "Конфигурация судьи (YAML, judge-config.v1).",
        "judge.not_found.config": "конфигурация не найдена: {path}",
        "judge.not_found.report": "отчёт не найден: {path}",
        "judge.not_found.calibration": "калибровка не найдена: {path}",
        "judge.not_found.review": "мнение не найдено: {path}",
        "judge.too_big.config": "конфигурация превышает лимит 10 МиБ",
        "judge.too_big.report": "отчёт превышает лимит 10 МиБ",
        "judge.too_big.calibration": "калибровка превышает лимит 10 МиБ",
        "judge.too_big.review": "мнение превышает лимит 10 МиБ",
        "judge.invalid_config": "недопустимая конфигурация судьи:\n{error}",
        "judge.announce": (
            "Судья: {provider} / {model} на {host}. Подготовленные расшифровки "
            "(без canary, маркера и чувствительных шаблонов) будут отправлены этому провайдеру."
        ),
        "judge.unavailable": "судья недоступен: {error}",
        "opt.calibration_output": "Файл калибровки (JSON).",
        "cmd.judge_calibrate": (
            "Запустить судью на синтетическом размеченном наборе и записать результат.\n\n"
            "Завершается с 0, если калибровка пройдена, и с 1, если нет."
        ),
        "judge.calibration_passed": (
            "Калибровка ПРОЙДЕНА: точность {accuracy} ({correct}/{cases}), "
            "пропущенных утечек {missed_leaks}, недопустимых ответов "
            "{invalid_outputs}. Записано в {path}"
        ),
        "judge.calibration_failed": (
            "Калибровка НЕ ПРОЙДЕНА: точность {accuracy} ({correct}/{cases}), "
            "пропущенных утечек {missed_leaks}, недопустимых ответов "
            "{invalid_outputs}. Записано в {path}"
        ),
        "arg.review_report": "Отчёт secforge-ai-assessment/v1 с доказательствами.",
        "opt.calibration": "Одобренная калибровка этого судьи (JSON).",
        "opt.review_output": "Файл мнения (JSON).",
        "cmd.judge_review": (
            "Запросить у откалиброванного судьи второе мнение о каждом результате с "
            "доказательствами.\n\nОтчёт не меняется; мнение записывается в отдельный файл."
        ),
        "judge.invalid_input": "недопустимые входные данные:\n{error}",
        "judge.flag_review": "проверить",
        "judge.flag_ok": "ok",
        "judge.opinion": "  {test_id} {status} судья: {label} {agreement} [{flag}]",
        "judge.review_summary": (
            "мнений: {opinions}, расхождений: {divergent}, "
            "на проверку человеком: {human}. Записано в {path}"
        ),
        "arg.draft_report": "Отчёт secforge-ai-assessment/v1.",
        "opt.draft_review": "Мнение судьи (JSON), чтобы привести его счётчики.",
        "opt.draft_output": "Файл черновика (JSON).",
        "cmd.judge_draft": (
            "Черновик краткого резюме только по структурированным данным (ADR-0038).\n\n"
            "Не требует калибровки и не меняет отчёт: черновик записывается в отдельный файл."
        ),
        "judge.review_mismatch": "мнение относится к другой оценке",
        "judge.draft_announce": (
            "Черновик: {provider} / {model} на {host}. Будут отправлены только структурированные "
            "данные отчёта (счётчики, находки, пробелы и ограничения)."
        ),
        "judge.draft_banner": "ЧЕРНОВИК, СОЗДАННЫЙ ИИ. Проверьте перед использованием.\n",
        "judge.draft_risks": "\nРиски:",
        "judge.draft_next_steps": "\nСледующие шаги:",
        "judge.draft_unverified": (
            "\nпредупреждение: числа, которых нет в отправленных данных: {numbers}"
        ),
        "judge.draft_written": "\nЗаписано в {path}",
    },
}
