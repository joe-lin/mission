# Mission Prompt 资产化方案

> 状态：已确认执行（目录式 5 文件/角色 + 23 个内联角色一并迁文件 + 先 P0/P1 样板后批量）
> 适用范围：`backend/` 内所有 Agent 人设、主 Agent 行为契约、工作流节点 prompt、工具/技能/意图契约。
> 配套规范：`backend/prompts/_schema.md`（5 块与 manifest 字段定义）、`backend/AGENTS.md`（项目规范）。

## 一、现状盘点（为什么做）

除 `backend/prompts/*.txt` 的 8 份人设外，生产链路约 100 处 prompt 硬编码散落在 30+ 文件：

| 类别 | 主要位置 | 问题 |
|---|---|---|
| 角色人设 | `prompts/*.txt`（8）、`roles/registry.py:ROLES`（23 个内联）、`agent_catalog_service._CHAT_PERSONA` / `_BUILTIN_META`、`stock_investment/workflow.py:debate_steps`、`agent_factory._PRD_HANDOFF_SPECIALIST` / `_HANDOFF_DELIVERY_RULES` | 同一角色 5 处并行维护，改一处必漏多处 |
| 主 Agent 契约 | `agent_factory._MISSION_INSTRUCTIONS`（2128 字）、`_SKILL_TOOL_GUIDANCE`、`AGENTS.md`、`chat_agent.tool_hint`、`build_chat_task` | 与 `workflow/SKILL.md`、`MANIFESTS`、工具 docstring 大面积重复；CLI 分支注入不存在的工具指令 |
| 聊天/访谈 | `chat_agent.build_plain_chat_prompt` / `build_agent_chat_prompt` / `build_prompt` / `build_grill_chat_prompt`、`tools/grill_me.py`、`grilling/SKILL.md` | `<<TOPIC_BRIEF>>` 契约三处不同严格度 |
| 工作流/边界 | `workflow_engine._attachment_prompt` / `_existing_file_prompt`、`agentflow_executor._READONLY_INSTRUCTIONS`、`runner._READONLY_INSTRUCTIONS`、`app/workflows/*`（约 20 组）、`event_worker._build_prompt` + `rules.json` | 两份 `_READONLY_INSTRUCTIONS` 同名不同义；`wechat_article._ARTICLE_PROMPT` 1251 字内联；事件默认模板与 `rules.json` 双份 |
| 工具/技能/意图 | `tools/*.py` docstring、`tool_registry.MANIFESTS`、7 份 `SKILL.md`、`intent_catalog._INTENTS`、`intent_router._INTENT_JSON_PROMPT` | 技能清单三套解析；工作流映射四处重复且 `_MISSION_INSTRUCTIONS` 漏 `picture-book` |
| 独立直连 LLM | `storycraft/api/text_generator.py`（9 组）、`rag_service._hyde`、`eval/judge.py`、`memory_service` / `memory_extract` | StoryCraft 内部逐字重复；记忆抽取 JSON 契约双份；默认风格配置不一致 |
| 实验脚本 | `docs/agent_test/*`、`praisonai_rag*.py` | 与生产口径相反（如要求严格 JSON vs 群聊禁 JSON），仅作历史参考 |

### P0 真冲突 / 行为风险
1. `agentflow_executor.py:22` 与 `runner.py:25` 两份 `_READONLY_INSTRUCTIONS` 内容不同、注入位置相反。
2. CLI 绑定链路 `chat_agent.py:331-340` 关闭 handoff、仅挂 `cli_dispatch`，但 `_MISSION_INSTRUCTIONS` 仍注入整段 `transfer_to_<role_id>` 与「必须调用 start_workflow」。
3. `_MISSION_INSTRUCTIONS` 工作流建议漏 `picture-book`（其余清单均有）。
4. `_PRD_HANDOFF_SPECIALIST` 与 `_HANDOFF_DELIVERY_RULES` 约 70% 逐条重复。

### P1 多源漂移 / P2 死代码
- 「不复述用户请求」5 处、「真实数据/禁止编造」4 处、「指令数据分离」3 处、事件默认模板与 `rules.json` 双份、记忆抽取 JSON 契约双份。
- `DELIBERATION_STANCE_BIAS` 无运行时消费者；`settings.main_prompt_path` / `report_prompt_path` 死配置；`utils/prompt_loader.py:76,114` 日志/注释笔误；StoryCraft 表单默认「卡通」与 `_enhance_prompt` 回退「漫画风」冲突。

## 二、目标架构

```
backend/prompts/
├── _schema.md                      # 5 块规范、manifest 字段、渲染顺序
├── PROMPT_ASSETS_PLAN.md           # 本方案文档
├── global/                         # 常驻规则（从 _MISSION_INSTRUCTIONS 等收敛）
│   ├── mission/                    # 主 Agent 5 块（待外置）
│   └── shared/                     # 已收敛：不复述 / 真实数据 / 指令数据分离 / 只读边界 / 转交约束 / 议事规则
├── roles/<role_id>/                # 23 个内置角色统一 bundle
│   ├── manifest.yaml               # id / version / updated_at / status / scenarios / description / avatar / category
│   ├── {system,task,constraints,examples,output_schema}.md
│   └── chat.md                     # 群聊/转交自然人设
├── workflows/<workflow_key>/<step>.md  # 长节点 prompt 外置（wechat_article / default_task / code_delivery）
└── rag_summarize/                  # 保留 {input}/{context} 占位符特例
```

### 5 块与场景化渲染
`system`（角色与长期规则）→ `constraints`（禁区）→ `task`（默认流程）→ `output_schema`（按场景选）→ `examples`（按需注入）。

同一角色按 `scenario` 选择输出契约，不再靠调用方打补丁：
- `deliberation`：立场标签 + 120 字 + 交锋（`DELIBERATION_RULES`）
- `chat`：自然人设、禁裸 JSON（原 `_CHAT_PERSONA`）
- `handoff`：完整专业交付、禁立场标签/JSON（原 `_HANDOFF_DELIVERY_RULES`）
- `workflow`：节点任务句 + 统一只读边界
- `event`：防注入 + 副作用审批协议

### 单一事实源收敛
- `roles/registry.py` 的 `ROLES` 只留 `id/agent_name/role_code`，23 个内联长 prompt 已迁到 bundle。
- `_CHAT_PERSONA` / `_BUILTIN_META` 的职责描述已收敛进 `manifest.yaml` 与 `chat.md` 变体。
- 主 Agent 指令按 `scenarios` 渲染：CLI / 无 handoff 分支不注入 `transfer_to_*` 与 `start_workflow` 段。
- 公共约束（不复述、真实数据、指令数据分离、只读边界、转交约束）各保留一份 `shared/*.md`。
- 工具 docstring 只写参数语义（function calling 必需）；触发条件与规则收敛到 `MANIFESTS` + `SKILL.md`。
- 技能清单收敛为 `tool_registry.read_skill_md()` 一套 frontmatter 解析器与一套注入标题。

### 版本管理
- `manifest.yaml` 带 semver + `updated_at` + `status`；全部资产入库，改动走 PR，commit 约定 `prompt(<scope>): ...`。
- 渲染器 `render(ref, scenario) -> (text, prompt_ref@version)`，带缓存；`audit_log` / `RunTrace` 记录 `prompt_ref@version` 以便回溯。
- `deploy_smoke.py` 从校验 8 个 `.txt` 升级为校验全部 bundle 齐全、版本合法、无残留占位符；新增 `tests/test_prompt_assets.py` 做场景契约回归。

## 三、分阶段路线与验收

| 阶段 | 范围 | 验收标准 |
|---|---|---|
| **P0 修冲突 + 死代码清理** | 合并两份 `_READONLY_INSTRUCTIONS`；CLI/无 handoff 分支按场景裁剪主 Agent 指令；补 `picture-book`；PRD 特例复用公共转交约束；删 `DELIBERATION_STANCE_BIAS` 与死配置；修笔误与默认风格 | 全量测试通过，指令/工具一致 |
| **P1 样板角色** | 建 `_schema.md`、`prompt_bundle.py` 渲染器与兼容层；迁移 `senior_engineer` 为 5 块 + manifest；`RoleSpec.resolved_prompt()` / `prompt_loader` 无缝兼容 | 样板角色渲染稳定、场景契约不串味、全量回归通过 |
| **P2 批量迁移** | 其余 7 份 `prompts/*.txt` + 23 个 `registry.ROLES` 内联角色全部迁 bundle；工作流长 prompt 外置；公共约束收敛；技能清单统一解析 | `registry.ROLES` 无内联 prompt；13 个工作流节点 prompt 与 6 份公共约束外置；技能 frontmatter 单一解析器；`deploy_smoke.py` 与 `test_prompt_bundles.py` 覆盖全量资产 |
| **P3 版本留痕** | `prompt_ref@version` 进 `RunTrace` / `chat_chain_summary` / `WorkflowRunState`；升级 `deploy_smoke.py`；`AGENTS.md` 补充改 prompt 规范 | 任意回答可回溯到具体 prompt 版本 |

> 当前状态：P0 / P1 / P2 / P3 全部落地并通过全量回归。
