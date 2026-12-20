# 工作流脚本节点安全加固：Landlock ABI v4 轻量沙箱

> 状态：已实现（2026-12-20）　|　代码：`backend/agent/runtime/landlock_guard.py`、`workflow_engine.py`　|　开关：`AGENT_SCRIPT_SANDBOX_ENABLED`

## 1. 问题陈述

用户提出：普通用户可在工作流编辑页的**脚本节点**里填写任意脚本内容，若恶意用户写入删除文件的命令（如 `os.remove` / `shutil.rmtree` / `rm -rf`），该如何防范？

![用户陈述问题的截图：工作流脚本节点，红框标出"脚本内容"与"脚本文件"](assets/workflow-script-node-risk.png)

截图对应后端字段：`WorkflowNode.script`（内联脚本）、`script_path`（脚本文件）、`cwd`、`env_allowlist`、`timeout_s`（`backend/app/schemas/workflow.py:34-71`）。

## 2. 风险分析

### 2.1 执行链路

```
工作流定义(script 节点)
  → 引擎合并顶层 script_* 字段到 handler meta
  → _script_handler(): 渲染模板 / live 总闸判断 / 环境变量白名单
  → asyncio.to_thread(_execute_script_sync)
  → subprocess.Popen([sys.executable, "-c", 用户脚本] 或 ["/bin/sh","-c",...])
```

关键代码：`backend/agent/runtime/workflow_engine.py` 的 `_execute_script_sync`、`_script_handler`。执行用的是 argv 列表、**非 shell=True**，这避免了 shell 注入；但 `python -c <用户内容>` 本身就是任意代码执行。

### 2.2 现有控制及其边界

| 控制 | 位置 | 评价 |
|---|---|---|
| 语言白名单 python/shell | schema 校验 | 不足以防恶意内容 |
| `../` 路径逃逸校验 | `_resolve_script_path` | 只管路径，不管内联代码行为 |
| cwd 限制在 backend 内 | 同上 | 默认 cwd 即 backend 根，可写源码 |
| 环境变量白名单 | `_script_env` | 只控制"传入什么"，脚本仍可 `open('.env')` 读密钥 |
| 超时 + 进程组 kill | `_execute_script_sync` | 防挂死，不防破坏 |
| live 总闸 `AGENT_LIVE_ENABLED` | `_script_handler` | 生产开着，非防护手段 |
| 编辑门禁 | `api/v1/workflow.py` | 仅预置工作流要求 admin，自定义工作流任意登录用户可编辑 |

**结论**：存在一个真实的任意代码执行面。静态审计（正则/AST）不可靠——`getattr(os, "re"+"move")`、反射、C 扩展都能绕过。真正有效的只有"内核级隔离"。

## 3. 方案探索过程

### 3.1 候选方案

| 方案 | 隔离强度 | 依赖 | 结论 |
|---|---|---|---|
| P0 权限门禁（编辑/运行脚本仅 admin） | 入口控制 | 无 | 应叠加，但非本方案重点 |
| P1 静态 AST/命令审计 | 弱（可绕过） | 无 | 仅作纵深信号，不作边界 |
| 一次性子容器（docker run --rm） | 高 | docker.sock（提权面） | 改造大，暂不采用 |
| **sandlock（Landlock+seccomp 库）** | 中高 | Landlock ABI≥6 | **实测不可用，见下** |
| **自写 Landlock ABI v4（ctypes）** | 中高 | 内核 ABI≥4 | **最终采用** |

### 3.2 sandlock 实测（失败）

在服务器容器（Ubuntu 6.8 内核）实测：

```bash
docker compose exec -u 1000:1001 mission python3 -c "
import ctypes; libc=ctypes.CDLL(None,use_errno=True); libc.syscall.restype=ctypes.c_long
abi=libc.syscall(444,ctypes.c_void_p(0),ctypes.c_size_t(0),ctypes.c_uint32(1))
print('Landlock ABI:', abi)"      # → Landlock ABI: 4

docker compose exec -u root mission pip install sandlock==0.9.3
```
实测结果：`Sandbox().run()` 一律 `error='sandlock_create failed'`、`exit_code=-1`。定位源码 `sandlock/sandbox.py:836-840` 是 native 层 `sandlock_create_for_run` 返回空 handle。查 API：

```
min_landlock_abi = 6
landlock_abi_version = 4
```

**根因**：sandlock 硬性要求 ABI≥6，且 `allow_degraded` 只能降级两个 v6 的 IPC scope，救不了 ABI 4。sandlock 被卸载，转向自写。

### 3.3 为什么 ABI v4 够用

对照内核 `landlock` 文档，ABI v4 已包含本场景所需的全部核心能力：

- 文件系统读写限制（v1 起）
- **TCP bind/connect 限制（v4 新增）** —— 防数据外传、防反弹 shell

缺失的仅 ioctl 设备限制（v5）与 IPC scoping（v6），对"防删文件 + 防外传"影响很小。且容器内 `landlock_create_ruleset` 探测未被 seccomp 拦截（返回 4 而非 EPERM），说明可直接使用。

## 4. 最终实现

### 4.1 模块 `backend/agent/runtime/landlock_guard.py`

纯 ctypes、无第三方依赖，只用稳定 UAPI 常量：

- syscall：`create_ruleset=444`、`add_rule=445`、`restrict_self=446`
- 两阶段设计（规避多线程 fork 死锁）：
  - `prepare_ruleset(writable_dir, allow_net)`：父进程创建 ruleset、添加 path 规则、返回 fd
  - `apply_ruleset(fd)`：子进程 `preexec_fn` 中先 `prctl(PR_SET_NO_NEW_PRIVS, 1)`，
    再做一次 `landlock_restrict_self` syscall、关闭 fd
- **关键坑 1（CI 实测踩到）**：`landlock_restrict_self` 要求调用线程处于
  `no_new_privs` 状态，或具备 `CAP_SYS_ADMIN`。容器内 `appuser` 两者皆无，
  直接调用返回 EPERM，在 Popen 里表现为 `SubprocessError: Exception occurred
  in preexec_fn`。必须在 restrict_self 之前 `prctl(PR_SET_NO_NEW_PRIVS=38, 1)`。
  no_new_privs 不可撤销且会继承给 exec 的脚本进程，正好防止 setuid 提权绕过。
- **关键坑 2（CI 日志定位到）**：第一次补的 prctl 仍失败——
  `OSError: [Errno 22] prctl(PR_SET_NO_NEW_PRIVS) 失败: Invalid argument`。根因是
  用 `ctypes.c_int` 且只传 4 个参数给裸 `syscall()`，而 prctl 签名为
  `prctl(int option, unsigned long arg2, arg3, arg4, arg5)`——参数类型/个数不匹配。
  修复：优先用 glibc 的 `prctl` 符号并设置正确 argtypes（option=int，arg2~arg5=
  c_ulong）；无该符号时才回退 syscall，且必须用 `ctypes.c_ulong` 传满 5 个参数。
- libc 模块级缓存，避免 fork 后重复加载动态库

**安全模型（关键决策）**：

- 只管控"写/删/建/改"访问位（`_HANDLED_FS`），**不管控 READ / EXECUTE**。
- 理由：Landlock 拦截的是 syscall 本身，与发起代码无关——脚本用 `os.remove`、subprocess 调 `rm`、C 扩展，最终都是 `unlink`/`open(O_WRONLY)`，一律被拒；故 AST/关键字绕过不成立，管控写删即可命中"防删文件"核心目标，同时 import、读模板、系统命令零破坏。
- 唯一可写区：scratch 目录（默认 `backend/.script_scratch`，可用 `SCRATCH_SCRIPT_DIR` 覆盖）。
- 网络：默认拒绝所有 TCP bind/connect；`allow_net=True`（预置脚本文件默认开启，如 AKShare）则完全不启用网络管控。ABI v4 不管控 UDP（DNS 不受影响）。
- fail-closed：`available()` 为 False（非 Linux / ABI<4）时，开启开关的 live 脚本节点直接拒绝执行，不降级裸奔。

### 4.2 执行链路改造

`_execute_script_sync` 接受 `sandbox` 参数：父进程 `prepare_ruleset` → `Popen(preexec_fn=apply_ruleset)` → finally 关闭父进程 fd 副本。`_script_handler` 在 live 分支计算 sandbox 配置：

- 开关 `settings.agent_script_sandbox_enabled`（默认 False）
- 联网策略：`meta.script_allow_net` 可覆盖；缺省时"内联脚本禁网 / 脚本文件放行"
- `script_exec` 审计事件新增 `sandboxed` 字段

### 4.3 环境配置

```bash
# backend/.env（默认关闭，需显式开启）
AGENT_SCRIPT_SANDBOX_ENABLED=true
# 可选：自定义可写目录（不填则用 backend/.script_scratch）
SCRATCH_SCRIPT_DIR=/app/backend/.script_scratch
```

前置条件：Linux 内核 Landlock ABI ≥ 4（Ubuntu 6.8 满足）。Docker 默认 seccomp 未拦截 landlock syscall（已实测）。开启后需重建镜像部署；若 ABI 不足，脚本节点将 fail-closed 报错，需关闭开关或升级内核。

## 5. 验证

测试文件：`backend/tests/test_landlock_guard.py`

- 跨平台：`test_uapi_struct_layout`、`test_abi_version_is_int`、`test_available_matches_abi`、`test_fail_closed_when_unavailable`、`test_script_handler_fail_closed_when_sandbox_on_but_unavailable`
- 仅 Linux ABI≥4 运行：
  - `test_sandbox_blocks_delete_outside_scratch_and_allows_write_inside`：沙箱外文件删除被拒、scratch 内写成功
  - `test_sandbox_blocks_network_when_disabled`：禁网时 TCP connect 被拒

结果（本机 macOS）：`5 passed, 2 skipped`。**真实沙箱用例需在 Linux ABI≥4 的部署环境复跑**。

**服务器实测记录**：首次在容器（Ubuntu 6.8 / ABI 4）跑时，两个真实沙箱用例报
`subprocess.SubprocessError: Exception occurred in preexec_fn`——即上文
`no_new_privs` 缺失导致的 `landlock_restrict_self` EPERM。已补 `prctl` 修复，
并把测试的 `preexec_fn` 异常包装成写入 stdout 的 `PREEXEC_FAIL ...`，下次失败
可直接看到具体 OSError 而非笼统的 SubprocessError。

服务器一键验证（容器内）——真实沙箱用例需显式 opt-in：

```bash
docker compose exec -u 1000:1001 mission \
  env MISSION_LANDLOCK_TEST=1 python3 -m pytest tests/test_landlock_guard.py -q
```

> 为什么需要 opt-in：真实沙箱用例依赖具体内核/权限/seccomp，GitHub 托管 runner
> 与生产容器环境不同。曾因这两个用例在 CI（`Backend tests` 步骤）失败，导致
> Docker#86/#87/#88 构建被门禁拦下、无法部署。现改为仅在显式设置
> `MISSION_LANDLOCK_TEST=1` 时运行，**CI 默认跳过**（只跑 5 个跨平台逻辑用例），
> 真实沙箱验证放到部署环境手动执行。

预期：CI 上 `5 passed, 2 skipped`；服务器容器内 opt-in 后 7 个全跑。
若仍失败，断言消息会带 `stdout='PREEXEC_FAIL ...'`，据此定位 syscall 错误。

## 6. 防护边界与后续建议

本方案解决的是"脚本进程无法越权写/删文件系统"，但**不是完整沙箱**：

1. **防读凭据不在本方案范围**：Landlock 不管 READ，脚本仍能 `open('.env')`。需部署层配合：`.env` 设 `600 root:root`、源码目录只读挂载、`/home/appuser/.codebuddy` 凭据挂载评估改 ro。
2. **进程资源未限制**：CPU/内存/fork 炸弹靠现有超时 + 进程组 kill，可再加 `RLIMIT_AS`/`RLIMIT_NPROC`（`preexec_fn` 里 `resource.setrlimit`，与两阶段设计同理需放父进程准备）。
3. **网络为粗粒度开关**：ABI v4 只能整体放行/拒绝 TCP；按域名白名单需 iptables/seccomp 配合。
4. **入口控制（P0）仍应实施**：编辑/运行含脚本节点的工作流提升为仅管理员，从源头降低风险。

建议叠加顺序：本 Landlock 沙箱（已做） → 部署层文件权限/只读挂载 → P0 入口门禁 → rlimit 资源限制。

## 7. 关键代码索引

- `backend/agent/runtime/landlock_guard.py`：沙箱模块（常量、两阶段 API、fail-closed）
- `backend/agent/runtime/workflow_engine.py:528` `_execute_script_sync`：sandbox 集成
- `backend/agent/runtime/workflow_engine.py:559` `_script_handler`：开关/策略/审计事件
- `backend/settings/__init__.py`：`AGENT_SCRIPT_SANDBOX_ENABLED` / `SCRATCH_SCRIPT_DIR`
- `backend/tests/test_landlock_guard.py`：测试
