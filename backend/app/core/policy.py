"""权限策略加载与启动一致性校验（身份/角色/scope 在 Logto，语义在 policy/*.yaml）。

设计约束（见 docs/permission-control-plan.md §1.3 / §2 / §4.3 / §7.0）：
- 不新增第三方依赖：优先 PyYAML，缺失时用本文件的受控 YAML 子集解析器；
- scope 名字真源在 Logto，语义真源在 permissions.yaml，通过 scope_schema_version 绑定；
- 启动时做 Logto scopes ∩ yaml scopes 交集校验，缺项即失败（fail-closed），不 warn 后继续；
- 运行期 Logto 变更不热生效；rules.json 声明 mode=live 但总闸关闭时按 fail-closed 拒绝。
"""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

BACKEND_ROOT = Path(__file__).resolve().parents[2]
POLICY_DIR = BACKEND_ROOT / "policy"
PERMISSIONS_FILE = POLICY_DIR / "permissions.yaml"
CANONICAL_FILE = POLICY_DIR / "approval_args_canonical.yaml"
RULES_FILE = BACKEND_ROOT / "rules.json"


class PolicySchemaError(RuntimeError):
    """策略文件 / Logto scope 清单不一致，必须 fail-closed。"""


# ── 受控 YAML 子集解析（无需 PyYAML） ─────────────────────────────────────────

def _strip_comment(line: str) -> str:
    single = double = False
    for i, ch in enumerate(line):
        if ch == "'" and not double:
            single = not single
        elif ch == '"' and not single:
            double = not double
        elif ch == "#" and not single and not double and (i == 0 or line[i - 1].isspace()):
            return line[:i]
    return line


def _split_top_level(text: str, sep: str = ",") -> list[str]:
    out: list[str] = []
    depth = 0
    quote = ""
    start = 0
    for i, ch in enumerate(text):
        if quote:
            if ch == quote and (i == 0 or text[i - 1] != "\\"):
                quote = ""
            continue
        if ch in ("'", '"'):
            quote = ch
        elif ch in "[{":
            depth += 1
        elif ch in "]}":
            depth -= 1
        elif ch == sep and depth == 0:
            out.append(text[start:i].strip())
            start = i + 1
    last = text[start:].strip()
    if last:
        out.append(last)
    return out


def _split_key_value(text: str) -> tuple[str, str] | None:
    quote = ""
    depth = 0
    for i, ch in enumerate(text):
        if quote:
            if ch == quote and (i == 0 or text[i - 1] != "\\"):
                quote = ""
            continue
        if ch in ("'", '"'):
            quote = ch
        elif ch in "[{":
            depth += 1
        elif ch in "]}":
            depth -= 1
        elif ch == ":" and depth == 0 and (i + 1 == len(text) or text[i + 1].isspace()):
            return text[:i].strip(), text[i + 1:].strip()
    return None


def _parse_scalar(raw: str) -> Any:
    text = raw.strip()
    if not text:
        return ""
    if (text.startswith('"') and text.endswith('"')) or (text.startswith("'") and text.endswith("'")):
        return text[1:-1]
    if text.startswith("[") and text.endswith("]"):
        return [_parse_scalar(x) for x in _split_top_level(text[1:-1])]
    if text.startswith("{") and text.endswith("}"):
        out: dict[str, Any] = {}
        for item in _split_top_level(text[1:-1]):
            kv = _split_key_value(item)
            if kv is None:
                raise PolicySchemaError(f"非法 flow map 条目: {item}")
            out[str(_parse_scalar(kv[0]))] = _parse_scalar(kv[1])
        return out
    low = text.lower()
    if low in ("true", "yes", "on"):
        return True
    if low in ("false", "no", "off"):
        return False
    if text.isdigit():
        return int(text)
    return text


def _parse_simple_yaml(text: str) -> dict[str, Any]:
    raw_lines = [_strip_comment(line) for line in text.splitlines()]
    root: dict[str, Any] = {}
    stack: list[tuple[int, Any]] = [(-1, root)]
    for idx, line in enumerate(raw_lines):
        if not line.strip():
            continue
        lineno = idx + 1
        if "\t" in line[: len(line) - len(line.lstrip(" "))]:
            raise PolicySchemaError(f"YAML 缩进不允许制表符: 第 {lineno} 行")
        indent = len(line) - len(line.lstrip(" "))
        content = line.strip()
        while len(stack) > 1 and (
            indent < stack[-1][0] or (isinstance(stack[-1][1], dict) and indent <= stack[-1][0])
        ):
            stack.pop()
        parent = stack[-1][1]
        if content.startswith("- ") or content == "-":
            if not isinstance(parent, list):
                raise PolicySchemaError(f"YAML 列表项缺少父列表: 第 {lineno} 行")
            item_text = content[2:].strip() if content.startswith("- ") else ""
            kv = _split_key_value(item_text)
            if kv is not None:
                item: Any = {str(_parse_scalar(kv[0])): _parse_scalar(kv[1])}
                if not kv[1]:
                    stack.append((indent + 2, item))
            else:
                item = _parse_scalar(item_text)
            parent.append(item)
            continue
        kv = _split_key_value(content)
        if kv is None:
            raise PolicySchemaError(f"非法 YAML 行: 第 {lineno} 行: {content}")
        if not isinstance(parent, dict):
            raise PolicySchemaError(f"YAML 映射项缺少父映射: 第 {lineno} 行")
        key = str(_parse_scalar(kv[0]))
        value = kv[1]
        if value:
            parent[key] = _parse_scalar(value)
        else:
            next_line = next((s for s in raw_lines[idx + 1:] if s.strip()), "")
            is_list = bool(next_line.strip()) and (
                next_line.strip().startswith("- ") or next_line.strip() == "-"
            ) and (len(next_line) - len(next_line.lstrip(" "))) > indent
            child: dict[str, Any] | list[Any] = [] if is_list else {}
            parent[key] = child
            stack.append((indent + 2 if is_list else indent, child))
    return root


def load_yaml(path: Path) -> dict[str, Any]:
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise PolicySchemaError(f"策略文件不可读: {path}") from exc
    try:
        import yaml  # type: ignore
    except ImportError:
        yaml = None
    if yaml is not None:
        data = yaml.safe_load(text)
    else:
        data = _parse_simple_yaml(text)
    if not isinstance(data, dict):
        raise PolicySchemaError(f"策略文件根节点必须是映射: {path}")
    return data


def load_permissions(path: Path | None = None) -> dict[str, Any]:
    return load_yaml(path or PERMISSIONS_FILE)


def load_canonical_rules(path: Path | None = None) -> dict[str, Any]:
    return load_yaml(path or CANONICAL_FILE)


# ── 一致性校验 ────────────────────────────────────────────────────────────────

def validate_scope_schema(permissions: dict[str, Any], remote_scopes: set[str] | None = None) -> None:
    """校验 yaml 内部 scope 引用与 Logto API Resource scope 集合的一致性。"""
    if permissions.get("default_effect") != "deny":
        raise PolicySchemaError("permissions.yaml 必须 default_effect: deny")
    if "scope_schema_version" not in permissions or not permissions.get("logto_resource_indicator"):
        raise PolicySchemaError("permissions.yaml 缺少 scope_schema_version 或 logto_resource_indicator")
    if "roles" in permissions:
        raise PolicySchemaError("permissions.yaml 不得定义 roles:，角色→scope 以 Logto 为单一事实源")
    scopes = permissions.get("scopes")
    if not isinstance(scopes, dict) or not scopes:
        raise PolicySchemaError("permissions.yaml 缺少 scopes 定义")
    declared = {str(k) for k in scopes}
    if remote_scopes is not None:
        missing_in_yaml = sorted(remote_scopes - declared)
        missing_in_logto = sorted(declared - remote_scopes)
        if missing_in_yaml or missing_in_logto:
            raise PolicySchemaError(
                "Logto scopes ∩ permissions.yaml scopes 不一致"
                f"（仅 Logto: {missing_in_yaml}；仅 yaml: {missing_in_logto}）"
            )
    tools = (permissions.get("resources") or {}).get("tools") or {}
    for tool, spec in tools.items():
        for scope in (spec or {}).get("scopes") or []:
            if str(scope) not in declared:
                raise PolicySchemaError(f"resources.tools.{tool} 引用未登记 scope: {scope}")
    for i, spec in enumerate((permissions.get("resources") or {}).get("mcp_risk") or []):
        for scope in (spec or {}).get("scopes") or []:
            if str(scope) not in declared:
                raise PolicySchemaError(f"resources.mcp_risk[{i}] 引用未登记 scope: {scope}")
    outbound = permissions.get("outbound") or {}
    if outbound.get("default_effect") != "deny" or outbound.get("body_binding") is not True:
        raise PolicySchemaError("outbound 必须 default_effect: deny 且 body_binding: true")
    channels = outbound.get("channels")
    if not isinstance(channels, dict) or not channels:
        raise PolicySchemaError("permissions.yaml 缺少 outbound.channels 外发通道登记")
    for channel, spec in channels.items():
        for scope in (spec or {}).get("scopes") or []:
            if str(scope) not in declared:
                raise PolicySchemaError(f"outbound.channels.{channel} 引用未登记 scope: {scope}")
    obo = permissions.get("on_behalf_of") or {}
    if obo.get("default") != "deny" or obo.get("require_act_claim") is not True:
        raise PolicySchemaError("on_behalf_of 必须 default: deny 且 require_act_claim: true")
    for scope in obo.get("forbidden_scopes") or []:
        if str(scope) not in declared:
            raise PolicySchemaError(f"on_behalf_of.forbidden_scopes 引用未登记 scope: {scope}")
    canonical_rel = str((permissions.get("startup_check") or {}).get("canonical_rules_file") or "")
    canonical_path = (BACKEND_ROOT.parent / canonical_rel) if canonical_rel.startswith("backend/") else (BACKEND_ROOT / canonical_rel)
    if not canonical_rel or not canonical_path.is_file():
        raise PolicySchemaError(f"审批规范化规则文件缺失: {canonical_rel}")
    canonical = load_canonical_rules(canonical_path)
    if int(canonical.get("canonical_version") or 0) < 1:
        raise PolicySchemaError("approval_args_canonical.yaml 缺少合法 canonical_version")
    if not isinstance(canonical.get("semantic_field_allowlist"), dict):
        raise PolicySchemaError("approval_args_canonical.yaml 缺少 semantic_field_allowlist")
    retention = permissions.get("audit_retention") or {}
    if retention.get("partition_by") != "occurred_at" or int(retention.get("archive_after_days") or 0) <= 0:
        raise PolicySchemaError("audit_retention 必须 partition_by: occurred_at 且 archive_after_days > 0")
    alert_rel = str(retention.get("alert_rules_file") or "")
    if not alert_rel or not (BACKEND_ROOT / alert_rel).is_file():
        raise PolicySchemaError(f"审计告警规则文件缺失: {alert_rel}")
    privacy = permissions.get("privacy") or {}
    if int(privacy.get("backup_retention_days") or 0) <= 0:
        raise PolicySchemaError("privacy.backup_retention_days 必须大于 0（备份 TTL）")
    legacy = str(permissions.get("legacy_empty_visibility") or "").strip().lower()
    if legacy not in ("shared", "admin_only"):
        raise PolicySchemaError("legacy_empty_visibility 仅允许 shared / admin_only")
    if os.getenv("MISSION_ENV", "").lower() in ("prod", "production") and legacy != "admin_only":
        raise PolicySchemaError("生产环境 legacy_empty_visibility 必须收口为 admin_only（P3 ②）")


def effective_mode(
    declared_mode: str, *, live_enabled: bool, enforce: bool = False,
    source: str = "mode",
) -> str:
    """统一 live 总闸：只有 AGENT_LIVE_ENABLED=true 才可能进入 live。

    chat / runner / workflow / event_worker / rules_autoloop 共用本函数，
    避免某条链路绕过总闸（§7.0 Blocker 2 Bug 3）。
    显式声明 dry_run 时保持 dry_run，避免总闸开启后「界面选 dry_run、实际走 live」
    导致 live 节点因缺少绑定审批票据而失败。
    """
    declared = str(declared_mode or "")
    if declared == "dry_run":
        return "dry_run"
    if declared == "live" and not live_enabled:
        if enforce:
            raise PolicySchemaError(
                f"{source} 声明 mode=live 但 AGENT_LIVE_ENABLED=false；"
                "启动校验 fail-closed（请开启总闸或将规则改为 dry_run）"
            )
        return "dry_run"
    return "live" if live_enabled else "dry_run"


def manifest_enforcement_enabled(permissions: dict[str, Any] | None = None) -> bool:
    """manifest 声明是否进入 fail-closed 真执行（settings 与 yaml 任一开启即开启）。"""
    import settings

    perms = permissions or load_permissions()
    startup = perms.get("startup_check") or {}
    yaml_flag = bool(startup.get("manifest_enforcement_enabled", perms.get("manifest_enforcement_enabled", False)))
    return bool(getattr(settings, "manifest_enforcement_enabled", False)) or yaml_flag


def resource_spec(name: str, *, permissions: dict[str, Any] | None = None) -> dict[str, Any]:
    """取 permissions.yaml:resources.tools 中该实体的策略声明（缺失返回空映射）。"""
    perms = permissions or load_permissions()
    tools = ((perms.get("resources") or {}).get("tools") or {})
    clean = str(name or "")
    if clean.startswith("mcp__"):
        return mcp_tool_spec(clean, permissions=perms)
    spec = tools.get(clean)
    return spec if isinstance(spec, dict) else {}


def mcp_tool_spec(tool_name: str, *, permissions: dict[str, Any] | None = None) -> dict[str, Any]:
    """MCP 逐工具风险分级：首个匹配的 mcp_risk 规则生效，未命中回落 mcp:*。"""
    from fnmatch import fnmatchcase

    perms = permissions or load_permissions()
    clean = str(tool_name or "")
    for spec in ((perms.get("resources") or {}).get("mcp_risk") or []):
        if not isinstance(spec, dict):
            continue
        pat = str(spec.get("pattern") or "")
        if pat and fnmatchcase(clean, pat):
            return spec
    fallback = ((perms.get("resources") or {}).get("tools") or {}).get("mcp:*") or {}
    return fallback if isinstance(fallback, dict) else {}


def script_network_whitelisted(script_path: str, *, permissions: dict[str, Any] | None = None) -> bool:
    """按 permissions.yaml:resources.script_network_whitelist 判定脚本联网白名单。

    默认禁网（fail-closed）：只有精确命中白名单的预置脚本路径才允许 Landlock 放行 TCP；
    用户 inline 脚本（script_path 为空）与未登记脚本一律禁网。
    """
    clean = str(script_path or "").strip().replace("\\", "/")
    if not clean:
        return False
    perms = permissions or load_permissions()
    patterns = ((perms.get("resources") or {}).get("script_network_whitelist") or [])
    from fnmatch import fnmatchcase
    for raw in patterns:
        pat = str(raw).strip().replace("\\", "/")
        if fnmatchcase(clean, pat):
            return True
        if pat.endswith("/**") and clean.startswith(pat[:-2]):
            return True
    return False


def require_bound_approval_on_rerun(permissions: dict[str, Any] | None = None) -> bool:
    """live 单节点重跑是否仍要求绑定审批票据（默认 True，fail-closed）。"""
    perms = permissions or load_permissions()
    gate = perms.get("live_gate") or {}
    return bool(gate.get("require_bound_approval_on_rerun", True))


def validate_live_gate(
    permissions: dict[str, Any], rules: dict[str, Any], *, live_enabled: bool, enforce: bool = False,
) -> str:
    """返回生效 mode；总闸关闭时 rules.json 的 live 不得生效。"""
    defaults = rules.get("defaults") or {}
    declared_modes = [str(defaults.get("mode") or "")]
    for rule in rules.get("rules") or []:
        declared_modes.append(str((rule.get("route") or {}).get("mode") or ""))
    has_live = any(m == "live" for m in declared_modes)
    require_startup = bool((permissions.get("startup_check") or {}).get("live_mode_requires_live_gate", True))
    if has_live and not live_enabled:
        if enforce and require_startup:
            raise PolicySchemaError(
                "rules.json 声明 mode=live 但 AGENT_LIVE_ENABLED=false；"
                "启动校验 fail-closed（请开启总闸或将规则改为 dry_run）"
            )
        return "dry_run"
    return "live" if live_enabled else "dry_run"


def fetch_logto_scopes(settings_module: Any) -> set[str]:
    """通过 Logto Management API 拉取 API Resource 的 scope 清单；任何失败都 fail-closed。"""
    endpoint = str(getattr(settings_module, "LOGTO_ENDPOINT", "") or "").strip().rstrip("/")
    m2m_id = str(getattr(settings_module, "LOGTO_M2M_APP_ID", "") or "").strip()
    m2m_secret = str(getattr(settings_module, "LOGTO_M2M_APP_SECRET", "") or "").strip()
    indicator = str(getattr(settings_module, "LOGTO_RESOURCE_INDICATOR", "") or "").strip()
    if not (endpoint and m2m_id and m2m_secret and indicator):
        raise PolicySchemaError(
            "启动 scope 交集校验已开启，但缺少 LOGTO_ENDPOINT / LOGTO_M2M_APP_ID / "
            "LOGTO_M2M_APP_SECRET / LOGTO_RESOURCE_INDICATOR，无法验证 Logto scope 清单"
        )
    try:
        import base64
        basic = base64.b64encode(f"{m2m_id}:{m2m_secret}".encode()).decode()
        token_req = urllib.request.Request(
            f"{endpoint}/oidc/token",
            data=urllib.parse.urlencode({
                "grant_type": "client_credentials",
                "resource": "https://api.logto.io",
            }).encode(),
            headers={
                "Authorization": f"Basic {basic}",
                "Content-Type": "application/x-www-form-urlencoded",
            },
            method="POST",
        )
        with urllib.request.urlopen(token_req, timeout=5) as resp:
            token = json.loads(resp.read().decode())["access_token"]
        headers = {"Authorization": f"Bearer {token}"}
        with urllib.request.urlopen(urllib.request.Request(f"{endpoint}/api/resources", headers=headers), timeout=5) as resp:
            resources = json.loads(resp.read().decode())
        resource_id = next((r["id"] for r in resources if r.get("indicator") == indicator), "")
        if not resource_id:
            raise PolicySchemaError(f"Logto 中未找到 API Resource: {indicator}")
        with urllib.request.urlopen(
            urllib.request.Request(f"{endpoint}/api/resources/{resource_id}/scopes", headers=headers), timeout=5
        ) as resp:
            scopes = json.loads(resp.read().decode())
        return {str(s["name"]) for s in scopes if s.get("name")}
    except PolicySchemaError:
        raise
    except (urllib.error.URLError, KeyError, ValueError, OSError) as exc:
        raise PolicySchemaError(f"Logto scope 清单拉取失败（fail-closed）: {type(exc).__name__}: {exc}") from exc


def startup_validate(
    *, settings_module: Any = None, remote_scopes: set[str] | None = None,
    rules_path: Path | None = None, permissions_path: Path | None = None,
) -> dict[str, Any]:
    """应用启动 / 部署 smoke 的统一策略门禁；失败即抛 PolicySchemaError（非零退出）。"""
    permissions = load_permissions(permissions_path)
    can = load_canonical_rules()
    validate_scope_schema(permissions, remote_scopes)
    if settings_module is not None and bool(getattr(settings_module, "AUTH_ENABLED", False)):
        enabled = bool(getattr(settings_module, "mission_policy_startup_check", False))
        env_indicator = str(getattr(settings_module, "LOGTO_RESOURCE_INDICATOR", "") or "").strip()
        yaml_indicator = str(permissions.get("logto_resource_indicator") or "").strip()
        if env_indicator != yaml_indicator:
            raise PolicySchemaError(
                "LOGTO_RESOURCE_INDICATOR 与 permissions.yaml:logto_resource_indicator 不一致"
                f"（env: {env_indicator}；yaml: {yaml_indicator}）"
            )
        if enabled and remote_scopes is None:
            remote_scopes = fetch_logto_scopes(settings_module)
            validate_scope_schema(permissions, remote_scopes)
    rules = json.loads((rules_path or RULES_FILE).read_text(encoding="utf-8"))
    prod = os.getenv("MISSION_ENV", "").lower() in ("prod", "production")
    enforce = bool(permissions.get("manifest_enforcement_enabled")) or prod
    live_enabled = bool(getattr(settings_module, "agent_live_enabled", False)) if settings_module else False
    validate_live_gate(permissions, rules, live_enabled=live_enabled, enforce=enforce)
    return permissions
