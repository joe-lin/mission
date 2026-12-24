# Mission Agent 项目规范

Mission 是「单议题、多角色、受控执行」的决策控制台：对话/表单收口需求 → 角色 Agent 议事 → 编译计划 → 人工闸门授权 → 受控执行 → append-only 审计与事件箱回看。本文件由 PraisonAI `Agent(rules=...)` 自动注入 system prompt，改这里即改所有 Agent 的项目常识。

## 目录怎么组织

- `backend/app/`：`api/v1/`（HTTP 入口）、`services/`（编排与业务服务）、`repositories/`（数据访问）、`schemas/`（Pydantic 契约）、`workflows/`（内置工作流定义）、`middleware/`。
- `backend/agent/`：`agent_factory.py`（统一 PraisonAI Agent 工厂与 handoffs）、`roles/registry.py`（角色身份事实源）、`runtime/`（DAG 引擎、聊天编排、工具门禁）、`tools/`（工具与数据源加载器）、`skills/`（SKILL.md）、`llm/`（模型配置）。
- `backend/prompts/`：`roles/<role_id>/`（23 个角色 5 块 + manifest + chat 变体）、`global/shared/`（公共约束）、`workflows/<key>/<step>.md`（长节点 prompt）、`_schema.md`（格式规范）、`PROMPT_ASSETS_PLAN.md`（路线）。
- `backend/settings/`：配置唯一事实源；`backend/models/`：SQLAlchemy 模型；`backend/alembic/`：迁移；`backend/scripts/`：部署冒烟与运维脚本；`backend/tests/`：pytest 测试。
- `frontend/src/`：Vue 3 组件 / 视图 / Pinia store / API 封装；`frontend/tests/`：Vitest 测试。
- `docs/` 与 `backend/.env`、`docker-compose.yml` 仅本地参考，不入库；详细架构见 `docs/arch.md`，工程入口见 `README.md`。

## 单一事实源（改一处，两链可见）

- 配置只加在 `backend/settings/__init__.py`，业务代码不裸调 `os.getenv()`。
- 依赖只加在 `backend/pyproject.toml` 的 extras（`v2` / `rag` / `market` / `dingtalk`），与 Dockerfile / CI 保持一致。
- 角色身份元数据集中在 `backend/agent/roles/registry.py`；角色 prompt 正文、职责描述、头像与分类统一来自 `backend/prompts/roles/<role_id>/`（`manifest.yaml`、`chat.md`、5 块正文），由 `agent.roles.prompt_bundle` 渲染，供议事、群聊、工作流与 `handoffs` 共用；公共约束只在 `backend/prompts/global/shared/` 维护一份。
- 工作流定义与运行状态投影自 `audit_log`（`event` → 规则分派 → Agent → 人工闸门 → 审计 → 事件箱 timeline），不随意新增状态表。
- 长期记忆按 `user_id` 隔离（`mission_memory_config`），稳定 user_id 由调用方生成。
- 会话/工作流/定时器入口均采 contextvars capture，再由 `async_run` 的 `copy_context` 回传主链路；不要在线程池里丢掉 context。

## Do

- 所有 Agent 走 `agent_factory.build_agent()` 构造，统一使用 `model=`（PraisonAI 1.7.14 起 `llm=` 已废弃）、hooks、context、工具门禁与 `rules`。
- 外部写（发布、部署、对外发送等）必须先经人工审批；工具门禁与 `approver` 不可绕过。
- 高风险或第三方接口加超时与降级；AKShare 版本差异用签名裁剪与多候选回退，不绑死单一接口。
- 测试要覆盖真实执行链路：真实 DB + 真实 API + 真实 `run_once`，只 mock 不可达的 LLM/CLI；临时 SQLite 由 `tests/conftest.py` 固定，不连生产库。
- 修改提示词/角色/工具契约后同步补测试（`backend/tests/test_prompt_bundles.py`、`test_chat_skill_prompt.py`、`test_mission_agent.py`、`test_chat_workflow_bridge.py` 等）。
- 改 prompt 资产必先升 `manifest.yaml` 的 `version`（语义变更 minor、措辞纠错 patch）并更新 `updated_at` / `changelog`，然后跑 `python scripts/deploy_smoke.py` 与 `pytest -q tests/test_prompt_bundles.py`。

## Don't

- 不要在 `AGENTS.md`、代码或审计里写密钥、token、密码、手机号或邮箱；日志与入参快照需脱敏。
- 不要承诺具体耗时，不要把「已提交」说成「已完成」，不要复述用户请求当确认。
- 不要越过工具门禁、审批闸门或 `dry_run` 总闸；派发必须真正调用 `start_workflow`，转交必须真正调用 `transfer_to_<role_id>`。
- 不要在 `agent_factory` 顶层 import 重依赖（RAG / sklearn / mcp）；按需延迟导入，保持 import 期无网络与 DB 副作用。
- 不要用裸美股代码调用 A 股专用接口；非 A 股代码跳过 A 股新闻/基本面/社媒接口。
- 不要新增无超时的全市场扫描或会让 daemon 线程挂住解释器退出的调用。
- 不要在代码里新增长中文 prompt 字面量或第二套 SKILL.md frontmatter 解析；分别外置到 `prompts/workflows/` / `prompts/global/shared/`，技能解析统一用 `tool_registry.read_skill_md()`。

## 常用命令

```bash
cd backend && python -m pytest -q        # 后端测试（临时 SQLite）
cd backend && python scripts/deploy_smoke.py
cd backend && alembic upgrade head
cd frontend && npm test                  # Vitest
cd frontend && npm run build
cd frontend && npm run check:tokens
./mission.sh start | status | logs | stop # 本地四进程（main/worker/dingtalk/frontend）
```

CI（`.github/workflows/main.yml`）在 push `main` / tag / 手动触发时跑后端测试、部署冒烟、前端测试与构建，再构建镜像并调用 `deploy.sh`。
