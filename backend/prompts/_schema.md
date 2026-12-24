# Prompt Bundle 规范（_schema.md）

本文件定义 `backend/prompts/` 下角色 bundle、公共约束与工作流节点 prompt 的格式与渲染规则。加载/渲染器实现见 `agent/roles/prompt_bundle.py`；迁移路线见 `PROMPT_ASSETS_PLAN.md`。

## 1. 目录结构

```
roles/<role_id>/
├── manifest.yaml
├── system.md          # 必填：角色身份 + 长期规则
├── task.md            # 可选：默认任务流程
├── constraints.md     # 可选：禁区与红线
├── examples.md        # 可选：好结果标准 / 正反例
├── output_schema.md   # 可选：默认输出结构；可按场景覆盖
└── chat.md            # 可选：群聊/专家转交自然人设（目录与 handoff 复用）
```

场景变体以 `<block>.<scenario>.md` 命名，例如 `output_schema.chat.md`、`output_schema.deliberation.md`、`system.chat.md`。未命中变体时回退到同名基础块。

`global/shared/<name>.md` 存放跨 Agent 公共约束（不复述、真实数据、指令数据分离、只读边界、转交约束、议事规则），由 `shared(name)` 加载；`workflows/<workflow_key>/<step>.md` 存放外置工作流节点 prompt，由 `workflow_prompt(key, step, shared_blocks=...)` 加载并按需追加公共约束。

## 2. manifest.yaml 字段

| 字段 | 必填 | 说明 |
|---|---|---|
| `id` | 是 | 稳定角色 id，与 `roles/registry.py` 的 key 一致 |
| `version` | 是 | semver，如 `1.0.0`；语义变更升 minor，措辞/纠错升 patch |
| `updated_at` | 是 | `YYYY-MM-DD` |
| `status` | 是 | `active` / `deprecated` |
| `scenarios` | 否 | 支持的场景列表（默认 `deliberation,chat,handoff,workflow`） |
| `description` | 是 | 一句话职责，供前端目录与 handoff 工具描述复用 |
| `avatar` | 是 | 目录头像 emoji |
| `category` | 是 | 目录分类（deliberation / flow / research / moderator / investment） |
| `changelog` | 否 | 版本变更摘要 |

## 3. 渲染顺序与场景

固定顺序：`system → constraints → task → output_schema → examples`，用 `\n\n` 连接并 strip 首尾空白。相同 `ref + scenario + version` 渲染结果必须字节一致（便于缓存与审计）。

- `examples` 默认不注入，仅当 `include_examples=True` 时追加。
- `deliberation` 场景的输出契约由 `global/shared/deliberation_rules.md` 提供（`registry.DELIBERATION_RULES`），不再逐角色重复。
- `chat` / `handoff` 场景不包含议事 120 字立场标签；`workflow` 场景叠加统一只读边界。
- `chat.md` 供 `agent_catalog_service` 与 `handoff` 复用自然人设；未配置 `chat.md` 的角色回退 `deliberation` 完整渲染。

## 4. 写法约定

- 每块只写本块职责：`system` 不写当前任务步骤，`constraints` 不写身份介绍，`output_schema` 不写业务原则。
- 公约束（不复述用户请求、真实数据、指令数据分离、只读边界、转交约束）只在 `global/shared/` 维护一份，角色块用一句引用或不重复抄写。
- 不写密钥、token、个人信息或真实生产数据；示例必须显式标注 `[示例]`。
- 占位符统一 `{{var}}`；`rag_summarize` 的历史 `{input}` / `{context}` 作为特例保留，不混入角色 bundle。

## 5. 版本与兼容

- 所有 bundle 入库，改动走 PR；`RoleSpec.resolved_prompt()` 等既有接口保持返回 `str`，保证旧调用链零破坏。
- `render()` 返回 `prompt_ref@version`（角色用 manifest semver，如 `roles/senior_engineer@1.0.0`；公共约束与工作流节点用内容 sha256 前 8 位，如 `global/shared/no_parrot@1a2b3c4d`）。
- `loaded_prompt_refs()` 返回本进程已加载的全部 `ref@version`，自动写入 `RunTrace.prompt_refs`、`audit_log.chat_chain_summary.prompt_refs` 与 `WorkflowRunState.prompt_refs`，使任意回答可回溯到具体 prompt 版本。
- P2 已全量迁移：`roles/registry.py` 只登记身份元数据，旧 `prompts/*.txt` 角色人设已删除，仅保留 RAG 模板特例 `rag_summarize.txt`。
