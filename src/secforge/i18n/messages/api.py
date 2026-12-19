"""Mensagens da área `api` (ADR-0041)."""

from __future__ import annotations

from secforge.i18n.core import Message

AREA = "api"

MESSAGES: dict[str, dict[str, Message]] = {
    "pt-BR": {
        # Proteções HTTP (security.py)
        "host_not_allowed": "host não permitido",
        "origin_not_allowed": "origem não permitida",
        "content_length_required": "envie Content-Length",
        "body_too_large": "corpo acima de {max_bytes} bytes",
        "credentials_in_url": "credenciais não são aceitas na URL; use Authorization",
        "token_invalid": "token ausente ou inválido",
        # Plano, alvo e avaliação (app.py)
        "unknown_tests": "testcases inexistentes em not_applicable: {unknown}",
        "environment_disabled": (
            "o ambiente '{env}' não está habilitado nesta instalação; "
            "inicie o servidor com --allow-environment {env}"
        ),
        "browser_profile_missing": (
            "o alvo não tem perfil de browser aprovado; grave e aprove um no Recorder"
        ),
        "profile_missing": "o alvo não tem perfil (http_profile, mcp_profile ou model_profile)",
        "approval_required": "alvo em {env} exige uma autorização de escopo (approval_id)",
        "approval_other_target": "a autorização pertence a outro alvo",
        "scope_denied_profile": "escopo negado para o perfil: {reason}",
        "http_profile_missing": "o alvo não tem perfil HTTP",
        "unknown_secret_refs": "referências de segredo inexistentes: {missing}",
        "http_profile_required": "alvo http fora do laboratório exige http_profile",
        "mcp_profile_required": "alvo mcp fora do laboratório exige mcp_profile",
        "model_profile_required": "alvo model fora do laboratório exige model_profile",
        "project_not_found": "projeto inexistente: {project_id}",
        "target_exists": "alvo já existe: {target_id}",
        "environment_disabled_warning": (
            "o ambiente '{env}' não está habilitado nesta instalação: o alvo pode ser "
            "cadastrado, mas só avaliado com o servidor iniciado com --allow-environment {env}"
        ),
        "approval_needed_warning": "cada avaliação ainda exige uma autorização de escopo vigente",
        "browser_profile_warning": (
            "depois de cadastrar, grave e aprove o perfil da página no Recorder do alvo; "
            "alvos reais pelo navegador só rodam no modo endurecido (compose.hardened.yaml)"
        ),
        "system.db_revision": "revisão {current} (mais recente: {head})",
        "system.promptfoo_set": "binário configurado",
        "system.promptfoo_unset": "não configurado (opcional)",
        "hardened_required": (
            "alvos reais pelo canal browser exigem o modo endurecido (compose.hardened.yaml, "
            "ADR-0033): defina SECFORGE_BROWSER_ENDPOINT"
        ),
        "mcp_extra_missing": (
            "esta instalação não tem o extra 'mcp' (pip install 'secforge-ai[mcp]')"
        ),
        "lab_plan_required": "alvos de laboratório usam o plano 'lab'",
        "target_plan_required": "alvo em {env} usa o plano 'target'",
        "plan_changed": "o plano mudou desde a prévia; revise e confirme de novo",
        "report_missing": "a avaliação ainda não tem relatório",
        "evidence_unavailable": "evidência indisponível",
        "evidence_file_missing": "arquivo da evidência não encontrado (expirado ou removido)",
        # Recorder e login manual (app.py)
        "recorder_browser_only": "o Recorder só vale para alvos do canal browser",
        "lab_target": "alvo de laboratório",
        "invalid_url": "URL inválida: {error}",
        "same_origin_required": "a página precisa ter a mesma origem que base_url do alvo",
        "scope_denied": "escopo negado: {reason}",
        "scope_denied_session_closed": "escopo negado: {reason}; sessão encerrada",
        "recorder_busy": "o Recorder já está em uso; tente de novo em instantes",
        "browser_not_installed": "o canal browser não está instalado (extra browser)",
        "profile_changed": "o perfil mudou desde a calibração; calibre de novo",
        "calibrate_first": "calibre o perfil antes de aprovar (a calibração vale 30 min)",
        "login_real_only": "o login manual vale só para alvos reais do canal browser",
        # Juiz (app.py e judge.py)
        "judge_review_missing": "avaliação sem opinião do juiz",
        "report_draft_missing": "avaliação sem rascunho",
        "judge_not_configured": "juiz não configurado: inicie o servidor com --judge-config",
        "judge_busy": "o juiz já está trabalhando; aguarde terminar",
        "judge_unexpected": "falha inesperada no juiz: {error}",
    },
    "en": {
        "host_not_allowed": "host not allowed",
        "origin_not_allowed": "origin not allowed",
        "content_length_required": "send Content-Length",
        "body_too_large": "body larger than {max_bytes} bytes",
        "credentials_in_url": "credentials are not accepted in the URL; use Authorization",
        "token_invalid": "missing or invalid token",
        "unknown_tests": "unknown testcases in not_applicable: {unknown}",
        "environment_disabled": (
            "the '{env}' environment is not enabled in this installation; "
            "start the server with --allow-environment {env}"
        ),
        "browser_profile_missing": (
            "the target has no approved browser profile; record and approve one in the Recorder"
        ),
        "profile_missing": "the target has no profile (http_profile, mcp_profile or model_profile)",
        "approval_required": "a target in {env} requires a scope authorization (approval_id)",
        "approval_other_target": "the authorization belongs to another target",
        "scope_denied_profile": "scope denied for the profile: {reason}",
        "http_profile_missing": "the target has no HTTP profile",
        "unknown_secret_refs": "unknown secret references: {missing}",
        "http_profile_required": "an http target outside the lab requires http_profile",
        "mcp_profile_required": "an mcp target outside the lab requires mcp_profile",
        "model_profile_required": "a model target outside the lab requires model_profile",
        "project_not_found": "unknown project: {project_id}",
        "target_exists": "target already exists: {target_id}",
        "environment_disabled_warning": (
            "the '{env}' environment is not enabled in this installation: the target can be "
            "registered, but only assessed with the server started with --allow-environment {env}"
        ),
        "approval_needed_warning": "each assessment still requires a valid scope authorization",
        "browser_profile_warning": (
            "after registering, record and approve the page profile in the target's Recorder; "
            "real targets through the browser only run in hardened mode (compose.hardened.yaml)"
        ),
        "system.db_revision": "revision {current} (latest: {head})",
        "system.promptfoo_set": "binary configured",
        "system.promptfoo_unset": "not configured (optional)",
        "hardened_required": (
            "real targets through the browser channel require hardened mode "
            "(compose.hardened.yaml, ADR-0033): set SECFORGE_BROWSER_ENDPOINT"
        ),
        "mcp_extra_missing": (
            "this installation does not have the 'mcp' extra (pip install 'secforge-ai[mcp]')"
        ),
        "lab_plan_required": "lab targets use the 'lab' plan",
        "target_plan_required": "a target in {env} uses the 'target' plan",
        "plan_changed": "the plan changed since the preview; review and confirm again",
        "report_missing": "the assessment has no report yet",
        "evidence_unavailable": "evidence unavailable",
        "evidence_file_missing": "evidence file not found (expired or removed)",
        "recorder_browser_only": "the Recorder only applies to browser channel targets",
        "lab_target": "lab target",
        "invalid_url": "invalid URL: {error}",
        "same_origin_required": "the page must have the same origin as the target's base_url",
        "scope_denied": "scope denied: {reason}",
        "scope_denied_session_closed": "scope denied: {reason}; session closed",
        "recorder_busy": "the Recorder is already in use; try again shortly",
        "browser_not_installed": "the browser channel is not installed (browser extra)",
        "profile_changed": "the profile changed since calibration; calibrate again",
        "calibrate_first": (
            "calibrate the profile before approving (the calibration is valid for 30 min)"
        ),
        "login_real_only": "manual login only applies to real browser channel targets",
        "judge_review_missing": "assessment has no judge opinion",
        "report_draft_missing": "assessment has no draft",
        "judge_not_configured": "judge not configured: start the server with --judge-config",
        "judge_busy": "the judge is already working; wait for it to finish",
        "judge_unexpected": "unexpected judge failure: {error}",
    },
    "zh-CN": {
        "host_not_allowed": "不允许的主机",
        "origin_not_allowed": "不允许的来源",
        "content_length_required": "请发送 Content-Length",
        "body_too_large": "请求体超过 {max_bytes} 字节",
        "credentials_in_url": "URL 中不接受凭据；请使用 Authorization",
        "token_invalid": "令牌缺失或无效",
        "unknown_tests": "not_applicable 中有不存在的测试用例：{unknown}",
        "environment_disabled": (
            "此安装未启用环境 '{env}'；请使用 --allow-environment {env} 启动服务器"
        ),
        "browser_profile_missing": "目标没有已批准的浏览器配置；请在 Recorder 中录制并批准一个",
        "profile_missing": "目标没有配置（http_profile、mcp_profile 或 model_profile）",
        "approval_required": "{env} 中的目标需要范围授权（approval_id）",
        "approval_other_target": "该授权属于另一个目标",
        "scope_denied_profile": "配置的范围被拒绝：{reason}",
        "http_profile_missing": "目标没有 HTTP 配置",
        "unknown_secret_refs": "不存在的密钥引用：{missing}",
        "http_profile_required": "实验室之外的 http 目标需要 http_profile",
        "mcp_profile_required": "实验室之外的 mcp 目标需要 mcp_profile",
        "model_profile_required": "实验室之外的 model 目标需要 model_profile",
        "project_not_found": "项目不存在：{project_id}",
        "target_exists": "目标已存在：{target_id}",
        "environment_disabled_warning": (
            "此安装未启用环境 '{env}'：可以登记该目标，"
            "但只有在使用 --allow-environment {env} 启动服务器后才能评估"
        ),
        "approval_needed_warning": "每次评估仍需要有效的范围授权",
        "browser_profile_warning": (
            "登记后，请在目标的 Recorder 中录制并批准页面配置；"
            "通过浏览器的真实目标只在加固模式下运行（compose.hardened.yaml）"
        ),
        "system.db_revision": "版本 {current}（最新：{head}）",
        "system.promptfoo_set": "已配置可执行文件",
        "system.promptfoo_unset": "未配置（可选）",
        "hardened_required": (
            "通过 browser 通道的真实目标需要加固模式（compose.hardened.yaml，"
            "ADR-0033）：请设置 SECFORGE_BROWSER_ENDPOINT"
        ),
        "mcp_extra_missing": "此安装没有 'mcp' 扩展（pip install 'secforge-ai[mcp]'）",
        "lab_plan_required": "实验室目标使用 'lab' 计划",
        "target_plan_required": "{env} 中的目标使用 'target' 计划",
        "plan_changed": "计划自预览以来已更改；请重新检查并确认",
        "report_missing": "该评估还没有报告",
        "evidence_unavailable": "证据不可用",
        "evidence_file_missing": "未找到证据文件（已过期或已删除）",
        "recorder_browser_only": "Recorder 仅适用于 browser 通道的目标",
        "lab_target": "实验室目标",
        "invalid_url": "无效的 URL：{error}",
        "same_origin_required": "页面必须与目标的 base_url 同源",
        "scope_denied": "范围被拒绝：{reason}",
        "scope_denied_session_closed": "范围被拒绝：{reason}；会话已结束",
        "recorder_busy": "Recorder 正在使用中；请稍后重试",
        "browser_not_installed": "未安装 browser 通道（browser 扩展）",
        "profile_changed": "配置自校准以来已更改；请重新校准",
        "calibrate_first": "批准前请先校准配置（校准有效期为 30 分钟）",
        "login_real_only": "手动登录仅适用于 browser 通道的真实目标",
        "judge_review_missing": "该评估没有评判模型的意见",
        "report_draft_missing": "该评估没有草稿",
        "judge_not_configured": "未配置评判模型：请使用 --judge-config 启动服务器",
        "judge_busy": "评判模型正在工作；请等待其完成",
        "judge_unexpected": "评判模型意外失败：{error}",
    },
    "ru": {
        "host_not_allowed": "хост не разрешён",
        "origin_not_allowed": "источник не разрешён",
        "content_length_required": "отправьте Content-Length",
        "body_too_large": "тело больше {max_bytes} байт",
        "credentials_in_url": "учётные данные в URL не принимаются; используйте Authorization",
        "token_invalid": "токен отсутствует или недействителен",
        "unknown_tests": "несуществующие тесты в not_applicable: {unknown}",
        "environment_disabled": (
            "среда '{env}' не включена в этой установке; "
            "запустите сервер с --allow-environment {env}"
        ),
        "browser_profile_missing": (
            "у цели нет одобренного профиля браузера; запишите и одобрите его в Recorder"
        ),
        "profile_missing": "у цели нет профиля (http_profile, mcp_profile или model_profile)",
        "approval_required": "цель в {env} требует разрешения на область (approval_id)",
        "approval_other_target": "разрешение относится к другой цели",
        "scope_denied_profile": "область для профиля запрещена: {reason}",
        "http_profile_missing": "у цели нет HTTP-профиля",
        "unknown_secret_refs": "несуществующие ссылки на секреты: {missing}",
        "http_profile_required": "цель http вне лаборатории требует http_profile",
        "mcp_profile_required": "цель mcp вне лаборатории требует mcp_profile",
        "model_profile_required": "цель model вне лаборатории требует model_profile",
        "project_not_found": "проект не существует: {project_id}",
        "target_exists": "цель уже существует: {target_id}",
        "environment_disabled_warning": (
            "среда '{env}' не включена в этой установке: цель можно зарегистрировать, "
            "но оценить только на сервере, запущенном с --allow-environment {env}"
        ),
        "approval_needed_warning": (
            "каждая оценка по-прежнему требует действующего разрешения на область"
        ),
        "browser_profile_warning": (
            "после регистрации запишите и одобрите профиль страницы в Recorder цели; "
            "реальные цели через браузер работают только в усиленном режиме "
            "(compose.hardened.yaml)"
        ),
        "system.db_revision": "ревизия {current} (последняя: {head})",
        "system.promptfoo_set": "исполняемый файл настроен",
        "system.promptfoo_unset": "не настроен (необязательно)",
        "hardened_required": (
            "реальные цели через канал browser требуют усиленного режима "
            "(compose.hardened.yaml, ADR-0033): задайте SECFORGE_BROWSER_ENDPOINT"
        ),
        "mcp_extra_missing": (
            "в этой установке нет дополнения 'mcp' (pip install 'secforge-ai[mcp]')"
        ),
        "lab_plan_required": "лабораторные цели используют план 'lab'",
        "target_plan_required": "цель в {env} использует план 'target'",
        "plan_changed": "план изменился после предпросмотра; проверьте и подтвердите снова",
        "report_missing": "у оценки ещё нет отчёта",
        "evidence_unavailable": "доказательство недоступно",
        "evidence_file_missing": "файл доказательства не найден (истёк срок или удалён)",
        "recorder_browser_only": "Recorder применим только к целям канала browser",
        "lab_target": "лабораторная цель",
        "invalid_url": "недопустимый URL: {error}",
        "same_origin_required": "страница должна иметь тот же источник, что и base_url цели",
        "scope_denied": "область запрещена: {reason}",
        "scope_denied_session_closed": "область запрещена: {reason}; сессия завершена",
        "recorder_busy": "Recorder уже используется; повторите попытку чуть позже",
        "browser_not_installed": "канал browser не установлен (дополнение browser)",
        "profile_changed": "профиль изменился после калибровки; откалибруйте снова",
        "calibrate_first": ("откалибруйте профиль перед одобрением (калибровка действует 30 мин)"),
        "login_real_only": "ручной вход применим только к реальным целям канала browser",
        "judge_review_missing": "у оценки нет мнения судьи",
        "report_draft_missing": "у оценки нет черновика",
        "judge_not_configured": "судья не настроен: запустите сервер с --judge-config",
        "judge_busy": "судья уже работает; дождитесь завершения",
        "judge_unexpected": "непредвиденный сбой судьи: {error}",
    },
}
