# -*- coding: utf-8 -*-
"""运行时配置：环境变量 / .env 的**唯一**读取入口。
load_dotenv() 在本包首次导入时执行一次，路径显式锚定 backend/.env，不依赖进程 cwd：
    - 本地开发：读 backend/.env
    - 部署环境（CloudBase Run）：读进程环境变量，无 .env 也不报错（不覆盖已有环境变量）

约定：任何模块都不得再裸调 os.getenv()，新增配置项一律加到这里。
"""
from __future__ import annotations
import json
import os
import logging
from pathlib import Path
from dotenv import load_dotenv
logger = logging.getLogger("mission.settings")

# 三层根口径（A-PLAN.md 9.5 ⑤，全文唯一事实源）：
#   mission/ = 整个项目根、frontend/ = 前端根、backend/ = 后端根。
# 本模块所在的 backend/ 即后端根，也是 alembic.ini 的 prepend_sys_path=. 的 cwd。
# .env 与 mission.db 都落在后端根下；显式传路径，避免依赖进程 cwd。
backend_dir = Path(__file__).resolve().parent.parent  # settings/ 的上一级才是后端根 backend/
repo_root = backend_dir.parent                        # 项目根 mission/
load_dotenv(str(backend_dir / ".env"))

# 兼容旧变量名：root_dir 的语义是后端根 backend/，不是项目根 mission/。
root_dir = backend_dir
def _get(name: str, default: str = "") -> str:
    return os.getenv(name, default)


def _bool(name: str, default: bool = False) -> bool:
    v = os.getenv(name)
    if v is None:
        return default
    return v.strip().lower() in ("1", "true", "yes", "y", "on")


def _int(name: str, default: int = 0) -> int:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    return int(raw)


# ==================== 数据库：生产 PostgreSQL / 开发 SQLite ====================
# 生产入口就是 .env 里的 MISSION_DB_URL（与 LOGTO_DB_URL 同风格），支持
# postgres:// 与 postgresql:// 两种 scheme。DB_URL 是兼容别名；
# POSTGRES_* 分项仅在两者都为空时作为 fallback；MISSION_DB_PATH 仅用于 SQLite。
MISSION_DB_URL = _get("MISSION_DB_URL", "").strip()
DB_URL = _get("DB_URL", "").strip()
DB_DRIVER = _get("DB_DRIVER", "sqlite").strip().lower()
# 仅 Alembic 迁移使用的覆盖入口（测试可把迁移指到临时库），不参与运行时引擎创建。
ALEMBIC_DB_URL = _get("ALEMBIC_DB_URL", "").strip()
DB_ECHO = _bool("DB_ECHO", False)

_db_path_raw = _get("MISSION_DB_PATH")
if _db_path_raw and not Path(_db_path_raw).is_absolute():
    # 相对路径一律相对 backend/ 解析，而不是随启动目录漂移。
    _db_path_raw = str((backend_dir / _db_path_raw).resolve())
if not _db_path_raw:
    # 默认 SQLite 库：迁移后落数据根 data/，迁移前自动回退旧位置 backend/。
    # 用 helper 的 _pick 语义（新位置有库或旧位置是软链→新，否则旧）。
    _new_db = backend_dir / "data" / "mission.db"
    _old_db = backend_dir / "mission.db"
    _data_dir_override = _get("MISSION_DATA_DIR")
    if _data_dir_override:
        _base = Path(_data_dir_override).expanduser()
        _new_db = (_base if _base.is_absolute() else backend_dir / _base) / "mission.db"
    _db_path_raw = str(_new_db if (_new_db.exists() or _old_db.is_symlink()) else _old_db)
db_path = _db_path_raw

POSTGRES_HOST = _get("POSTGRES_HOST", "127.0.0.1")
POSTGRES_PORT = _int("POSTGRES_PORT", 5432)
POSTGRES_USER = _get("POSTGRES_USER", "mission")
POSTGRES_PASSWORD = _get("POSTGRES_PASSWORD", "")
POSTGRES_DB = _get("POSTGRES_DB", "mission")


def _to_async_url(url: str) -> str:
    """把通用/同步 URL 归一到项目使用的异步 driver。

    postgres:// 是 libpq 别名，SQLAlchemy 2.x 不认识，必须换成 postgresql://。
    """
    if not url:
        return url
    scheme, sep, rest = url.partition("://")
    if not sep:
        return url
    base, _, driver = scheme.partition("+")
    if base == "postgres":
        base = "postgresql"
    if base == "sqlite":
        return f"sqlite+aiosqlite://{rest}" if not driver else url
    if base == "postgresql":
        # psycopg3 的 SQLAlchemy dialect 同时支持 sync/async，统一收敛到 psycopg。
        if driver in ("", "psycopg2", "psycopg"):
            return f"postgresql+psycopg://{rest}"
        return f"{base}+{driver}://{rest}"  # asyncpg 等已是异步 driver
    return url


def _to_sync_url(url: str) -> str:
    """同步入口（备份/工具）使用；psycopg3 同一 dialect 同时支持 sync/async。"""
    if url.startswith("sqlite+aiosqlite://"):
        return "sqlite://" + url[len("sqlite+aiosqlite://"):]
    if url.startswith("postgresql+asyncpg://"):
        return "postgresql+psycopg://" + url[len("postgresql+asyncpg://"):]
    return url


def _resolve_db_uri() -> str:
    # 生产 .env 已配置 MISSION_DB_URL，优先于一切分项/别名。
    if MISSION_DB_URL:
        return _to_async_url(MISSION_DB_URL)
    if DB_URL:
        return _to_async_url(DB_URL)
    if DB_DRIVER == "sqlite":
        return "sqlite+aiosqlite:///" + db_path
    if DB_DRIVER in ("postgresql", "postgres", "pg"):
        from urllib.parse import quote_plus
        return (
            f"postgresql+psycopg://{quote_plus(POSTGRES_USER)}:{quote_plus(POSTGRES_PASSWORD)}"
            f"@{POSTGRES_HOST}:{POSTGRES_PORT}/{POSTGRES_DB}"
        )
    raise RuntimeError(f"不支持的 DB_DRIVER={DB_DRIVER!r}；可选 sqlite / postgresql")


DB_URI = _resolve_db_uri()
SYNC_DB_URI = _to_sync_url(DB_URI)
DB_DIALECT = DB_URI.split(":", 1)[0].split("+", 1)[0]


def mask_url(url: str) -> str:
    """日志脱敏：postgresql+psycopg://user:secret@host/db → ...:***@host/db。"""
    import re
    return re.sub(r"(?<=:)[^:@/]+(?=@)", "***", url)


# ==================== 日志 ====================
LOG_LEVEL = _get("LOG_LEVEL", "INFO").upper()



chat_model = _get("CHAT_MODEL", "")
chat_api_key = _get("CHAT_API_KEY", "")
chat_base_url = _get("CHAT_BASE_URL", "")


praison_chat_model = _get("PRAISON_CHAT_MODEL", "")
praison_api_key = _get("PRAISON_API_KEY", "")
praison_base_url = _get("PRAISON_BASE_URL", "")

embedding_model = _get("EMBEDDING_MODEL", "")
embedding_api_key = _get("EMBEDDING_API_KEY", "")
embedding_base_url = _get("EMBEDDING_BASE_URL", "")

# 向量库
collection_name = "mission"
persist_directory = "data/chroma_db"
k = 6
# 检索后重排：向量召回 candidate_k 条候选，再用交叉编码器 rerank 取前 k 条。
# 基础 bi-encoder 对“问句 vs 密集事实清单”类查询排序偏弱，reranker 可显著纠正。
rerank_model = _get("RERANK_MODEL", "BAAI/bge-reranker-v2-m3")
candidate_k = _int("CANDIDATE_K", 20)
# HyDE：检索前先用 LLM 生成“假设性答案”作为检索嵌入，弥补 bi-encoder
# 对“抽象问句 vs 密集事实清单”匹配弱的短板。可设 HYDE_ENABLED=false 关闭。
hyde_enabled = _bool("HYDE_ENABLED", True)
data_path = "data"
md5_hex_store = "rag/md5.txt"
allow_knowledge_file_type = ["txt","pdf"]

chunk_size = 200
chunk_overlap = 20
separators = ["\n\n", "\n", "。", ".","?","？","!", "；"," ",""]

#prompts（角色人设已迁到 prompts/roles/*/ bundle；仅保留 RAG 模板特例路径）
rag_summarize_prompt_path = "prompts/rag_summarize.txt"

# ==================== B10 · D4 真实 Agent 执行 / LLM 服务 ====================
# A-PLAN.md 9.2 B10 / 10.2：外部 API 调用须逐项登记 endpoint、数据出域范围与
# 超时 / 重试策略。密钥仍只从环境变量读，禁止落 SQLite，也禁止写入审计日志。
# AGENT_LIVE_ENABLED 是服务端总闸，代码默认值保持 False（测试 / CI / 未显式配置
# 的环境一律关闭），运行时由环境变量注入。本机已于 2026-11-15 依 Joe 明确指令在
# backend/.env 置 true 开闸，登记见 signoff-b10-landing-adr.md §7；guard 的
# live_total_switch 及其余校验项不因开闸而减少。
agent_llm_backend = _get("AGENT_LLM_BACKEND", "praison")  # praison | langchain
agent_llm_timeout = _int("AGENT_LLM_TIMEOUT", 600)
agent_llm_max_retries = _int("AGENT_LLM_MAX_RETRIES", 2)
# PraisonAI 在 verbose=True 时会把「流式 Generating 面板 + 结束 Response 面板」各打一次，
# 同一份回答打印两遍。默认关闭库内 Rich 打印，由 LLMService 自己用标准 logging 打
# 一条摘要（含耗时/字数，脱敏）。需要库级详细面板时置 true。
agent_llm_verbose = _get("AGENT_LLM_VERBOSE", "false").lower() in ("1", "true", "yes")
agent_live_enabled = _bool("AGENT_LIVE_ENABLED", False)

# 工作流脚本节点 Landlock 沙箱（docs/script-sandbox-landlock.md）。
# 默认关闭：需要在 Linux 内核 Landlock ABI>=4 的部署环境显式开启；开启后
# 脚本子进程在沙箱内运行，唯一的写权限目录是 SCRATCH_SCRIPT_DIR。
# fail-closed：开启但内核不支持时，live 脚本节点直接拒绝执行，不降级裸奔。
agent_script_sandbox_enabled = _bool("AGENT_SCRIPT_SANDBOX_ENABLED", False)
agent_script_scratch_dir = _get("SCRATCH_SCRIPT_DIR", "")

# ── 权限策略门禁（docs/permission-control-plan.md §7.0）──────────────────────
# manifest_enforcement_enabled：过渡期默认 false（声明未接执行器不误伤存量）；
# P0 三个 Bug 修完、P1 执行器全量接线后切 true，声明未接执行器即 fail-closed。
manifest_enforcement_enabled = _bool("MANIFEST_ENFORCEMENT_ENABLED", False)
# 启动时拉取 Logto API Resource scopes 与 permissions.yaml 做交集校验（fail-closed）。
# 生产必须显式开启；本地 dev / CI 未接 Logto 时保持关闭，仅做本地策略文件一致性校验。
mission_policy_startup_check = _bool("MISSION_POLICY_STARTUP_CHECK", False)
# 即时撤销共享存储（principal_invalidation）前置校验；生产 AUTH_ENABLED=true 时必须开启。
principal_invalidation_enabled = _bool("PRINCIPAL_INVALIDATION_ENABLED", False)
# 存量空归属行灰度可见性：默认 shared（本人按 request_id/session_id 可捞回），
# 归因覆盖率达标后切 admin_only。
# P3 ② 口径收口：灰度期可临时设 shared；目标态默认 admin_only
legacy_empty_visibility = _get("LEGACY_EMPTY_VISIBILITY", "admin_only").strip().lower()
# 数据库级 WORM 触发器（禁 UPDATE/DELETE audit_log），仅生产开启；
# 与 prev_hash/row_hash 哈希链配合构成 append-only 审计存储。
audit_worm_enabled = _bool("AUDIT_WORM_ENABLED", False)

# ── 意图识别体系（docs/intent-redesign.md）──────────────────────────────
# 阶段一默认 shadow：classify() 只写 intent_trace 审计，不参与实际路由。
# 开启 router 后才把 IntentEnvelope 桥接到既有 workflow_starts 契约；
# LLM 层与缺槽澄清各自独立开关，默认关闭以守住 dry_run 不联网 / 不改现有行为。
intent_router_enabled = _bool("INTENT_ROUTER_ENABLED", False)
intent_llm_enabled = _bool("INTENT_LLM_ENABLED", False)
intent_clarification_enabled = _bool("INTENT_CLARIFICATION_ENABLED", False)

# Event inbox Worker：闭环五组件的常驻驱动（timer 到期 / pending 事件 / outbox 投递）。
# 默认 True 以保证「回答→inbox→run→outbox→用户」自动闭环；如需纯手动 drain 可显式置 False。
# FastAPI lifespan 起常驻 worker，写事件/outbox 任务时以 asyncio.Event 唤醒。
event_worker_enabled = _bool("EVENT_WORKER_ENABLED", True)

# Outbox 通道插件配置（数据驱动启用）：JSON 对象，键为通道名，值为参数。
#   {"local_event":{"enabled":true},"webhook":{"enabled":true,"url":"https://...","token":"..."}}
# 未配置/空对象时回落到默认站内事件通道。具体投递由 app/channels 适配器完成，
# 内核 event_worker 不 import 具体通道、不做网络调用。
def _notification_channels() -> dict:
    raw = _get("NOTIFICATION_CHANNELS", "").strip()
    if not raw:
        return {"local_event": {"enabled": True}}
    try:
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, dict) else {"local_event": {"enabled": True}}
    except (ValueError, TypeError):
        logger.warning("invalid NOTIFICATION_CHANNELS JSON, fallback to local_event")
        return {"local_event": {"enabled": True}}


notification_channels = _notification_channels()


# 钉钉 Stream 双向通道（Phase 2）：凭据与总开关只放 env，绝不落库。
# ClientId/ClientSecret 来自 open-dev.dingtalk.com 企业内部应用 + 机器人 Stream 模式。
dingtalk_stream_enabled = _bool("DINGTALK_STREAM_ENABLED", False)
dingtalk_client_id = _get("DINGTALK_CLIENT_ID", "")
dingtalk_client_secret = _get("DINGTALK_CLIENT_SECRET", "")
# allowlist 启动初始值（JSON 数组）；运营期变更走 app_config（append-only）覆盖。
def _dingtalk_allowed_users() -> list[str]:
    raw = _get("DINGTALK_ALLOWED_USERS", "").strip()
    if not raw:
        return []
    try:
        parsed = json.loads(raw)
        return [str(x) for x in parsed] if isinstance(parsed, list) else []
    except (ValueError, TypeError):
        logger.warning("invalid DINGTALK_ALLOWED_USERS JSON, fallback to empty")
        return []


dingtalk_allowed_users = _dingtalk_allowed_users()
dingtalk_allow_all_users = _bool("DINGTALK_ALLOW_ALL_USERS", False)
# 消息驱动方式：chat（走 chat_service 对话）或 inbox（回灌 waiting workflow run）
dingtalk_stream_mode = _get("DINGTALK_STREAM_MODE", "chat")


def _event_sources() -> dict:
    raw = _get("EVENT_SOURCES", "").strip()
    if not raw:
        return {"webhook": {"enabled": True}}
    try:
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, dict) else {"webhook": {"enabled": True}}
    except (ValueError, TypeError):
        logger.warning("invalid EVENT_SOURCES JSON, fallback to webhook")
        return {"webhook": {"enabled": True}}


event_sources = _event_sources()


# GitHub 回写评论用 PAT（repo 权限）；未配置时回写静默跳过，不阻断主流程。
github_token = _get("GITHUB_TOKEN", "")


def _event_routes() -> dict:
    """事件→Agent 分派规则。

    JSON 对象：{"routes": [
      {"source":"github", "types":["issues.opened",...], "mission_id":26,
       "target":{"kind":"agent","agent_id":"","mode":"live","group_id":""}}
    ]}
    未配置 = 空 routes（事件只落审计，不触发 agent）——fail-closed 保持行为不变。
    """
    raw = _get("EVENT_ROUTES", "").strip()
    if not raw:
        return {"routes": []}
    try:
        parsed = json.loads(raw)
        if isinstance(parsed, dict) and isinstance(parsed.get("routes"), list):
            return parsed
        if isinstance(parsed, list):
            return {"routes": parsed}
    except (ValueError, TypeError):
        logger.warning("invalid EVENT_ROUTES JSON, fallback to no routes")
    return {"routes": []}


event_routes = _event_routes()


# Agent 后端适配器（Agent Adapter 插件）：JSON 对象，键=适配器名，值=参数。
# 内置预设：command（通用 CLI）/ codebuddy（codebuddy -p {prompt}）。
# 未绑定 agent 时全部走原 SDK 链路；绑定在 AGENT_ADAPTER_BINDINGS 或 audit_log 快照中维护。
def _agent_adapters() -> dict:
    raw = _get("AGENT_ADAPTERS", "").strip()
    if not raw:
        return {}
    try:
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, dict) else {}
    except (ValueError, TypeError):
        logger.warning("invalid AGENT_ADAPTERS JSON, fallback to builtin presets")
        return {}


agent_adapters = _agent_adapters()


def _agent_adapter_bindings() -> dict:
    raw = _get("AGENT_ADAPTER_BINDINGS", "").strip()
    if not raw:
        return {}
    try:
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, dict) else {}
    except (ValueError, TypeError):
        logger.warning("invalid AGENT_ADAPTER_BINDINGS JSON, ignore bindings")
        return {}


agent_adapter_bindings = _agent_adapter_bindings()

# B10 鉴权（2026-11-15 Joe 签字 ① C / ② A / ③ A，见 brief-b10-authentication.md §5）
# ① C 分层 + fail-fast：凭证留空时 dry_run / 本地仍可用；但总闸一旦打开而凭证未配置，
#    启动期自检直接失败，防止「忘配 token 就把 live 端点暴露到反代」。
agent_run_token = _get("AGENT_RUN_TOKEN", "")
if agent_live_enabled and not agent_run_token:
    raise RuntimeError(
        "鉴权决策 ① C：AGENT_LIVE_ENABLED=true 时必须配置 AGENT_RUN_TOKEN，"
        "请写入 backend/.env 或关闭总闸"
    )
# ② A 统一服务端签发，生命周期为请求级（消歧以 arch.md:451 ③ 为准）；
#    不再提供 header / body 信任模式，也不建 users / auth_* 表。
agent_actor_ref_mode = "server"
# ③ A approval_ref 必须绑定本议题最近一条 approved 的 gate_approval.id，
#    强制且不可配置关闭（不再是开关，见 guard.check）。
agent_require_bound_approval = True

# ==================== Logto 账户系统（默认关闭，AUTH_ENABLED=true 才生效） ====================
# 设计见 docs/logto-auth-integration.md：后端 BFF 持有 token，前端只有 HttpOnly 签名 Cookie。
def _env_flag(name: str, default: str = "false") -> bool:
    return _get(name, default).strip().lower() in {"1", "true", "yes", "on"}


AUTH_ENABLED = _env_flag("AUTH_ENABLED")
LOGTO_ENDPOINT = _get("LOGTO_ENDPOINT").strip().rstrip("/")
LOGTO_APP_ID = _get("LOGTO_APP_ID").strip()
LOGTO_APP_SECRET = _get("LOGTO_APP_SECRET").strip()
LOGTO_BASE_URL = _get("LOGTO_BASE_URL", "http://127.0.0.1:8000").strip().rstrip("/")
LOGTO_POST_LOGOUT_REDIRECT_URI = _get("LOGTO_POST_LOGOUT_REDIRECT_URI", "http://127.0.0.1:5173/").strip()
# 与 backend/policy/permissions.yaml:logto_resource_indicator 保持一致；
# 环境变量可按实例覆盖，但 startup_validate 会校验两侧必须相同（fail-closed）。
LOGTO_RESOURCE_INDICATOR = _get("LOGTO_RESOURCE_INDICATOR", "https://api.mission.datstory.chat/").strip()
LOGTO_M2M_APP_ID = _get("LOGTO_M2M_APP_ID").strip()
LOGTO_M2M_APP_SECRET = _get("LOGTO_M2M_APP_SECRET").strip()
AUTH_SESSION_SECRET = _get("AUTH_SESSION_SECRET").strip()
# 短 TTL + refresh rotation：BFF 会话默认 2 小时，刷新时单调递增 session_ordinal
# 并写共享撤销票据（principal_invalidation），旧 Principal 立即作废。
AUTH_SESSION_TTL = int(_get("AUTH_SESSION_TTL", str(2 * 3600)))
AUTH_REFRESH_ROTATION_ENABLED = _bool("AUTH_REFRESH_ROTATION_ENABLED", True)
AUTH_COOKIE_NAME = "mission_session"

# Logto 托管页面：登录后改密码（Account Center）与忘记密码（Sign-in Experience）。
# 默认由 LOGTO_ENDPOINT 派生，如需自定义域名/路径可用同名环境变量覆盖。
# account/password 带 redirect 参数，改密完成后回到 Mission 前端。
from urllib.parse import quote as _urlquote

LOGTO_ACCOUNT_PASSWORD_URL = _get("LOGTO_ACCOUNT_PASSWORD_URL").strip() or (
    f"{LOGTO_ENDPOINT}/account/password?redirect={_urlquote(LOGTO_POST_LOGOUT_REDIRECT_URI, safe='')}"
    if LOGTO_ENDPOINT else ""
)
LOGTO_FORGOT_PASSWORD_URL = _get("LOGTO_FORGOT_PASSWORD_URL").strip() or (
    f"{LOGTO_ENDPOINT}/forgot-password" if LOGTO_ENDPOINT else ""
)

if AUTH_ENABLED:
    missing = [
        name for name, value in (
            ("LOGTO_ENDPOINT", LOGTO_ENDPOINT), ("LOGTO_APP_ID", LOGTO_APP_ID),
            ("LOGTO_APP_SECRET", LOGTO_APP_SECRET), ("AUTH_SESSION_SECRET", AUTH_SESSION_SECRET),
        ) if not value
    ]
    if missing:
        raise RuntimeError(
            "AUTH_ENABLED=true 但未配置: " + ", ".join(missing) + "；请写入 backend/.env"
        )
    if len(AUTH_SESSION_SECRET.encode()) < 32:
        raise RuntimeError("AUTH_SESSION_SECRET 至少 32 字节；请用 secrets.token_urlsafe(32) 生成")