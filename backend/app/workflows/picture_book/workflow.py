"""绘本制作内置工作流定义（StoryCraft 能力已内置到本项目）。"""
from __future__ import annotations

from app.schemas.workflow import WorkflowDefinition, WorkflowEdge, WorkflowNode

PICTURE_BOOK_ID = "picture-book"
SCRIPTS_PREFIX = "app/workflows/picture_book/scripts"

_PICTURE_BOOK_ENV = [
    "API_KEY", "API_ENDPOINT", "TEXT_MODEL",
    "IMAGE_SERVICE", "IMAGE_SIZE", "ARK_API_KEY", "ARK_BASE_URL",
    "DOUBAO_IMAGE_MODEL", "TONGYI_IMAGE_URL", "TONGYI_IMAGE_MODEL",
]


def picture_book_workflow() -> WorkflowDefinition:
    """绘本制作流水线（内置 StoryCraft 能力，不依赖外部仓库）。

    节点按 StoryCraft 的真实阶段拆分：配置校验 → 中文故事 → 人工确认 →
    翻译/提示词/插画 → 产物校验 → 人工确认 → PDF 导出。
    真实外部调用只在 live 模式执行；dry_run 下 script 节点只输出脚本预览。
    """

    def script_node(
        node_id: str, name: str, script: str, column: int, row: int,
        depends_on: list[str], template: str,
    ) -> WorkflowNode:
        return WorkflowNode(
            id=node_id, name=name, kind="script", ref=node_id,
            position={"x": float(column * 260), "y": float(row * 120)},
            depends_on=list(depends_on),
            script_language="python",
            script_path=f"{SCRIPTS_PREFIX}/{script}",
            timeout_s=300,
            cwd="",
            env_allowlist=list(_PICTURE_BOOK_ENV),
            meta={
                # 节点配置面板读写 meta 中的脚本字段；此处与顶层字段保持一致，
                # 让用户能在页面上看到真实脚本并在 live 下执行。
                "script_language": "python",
                "script_path": f"{SCRIPTS_PREFIX}/{script}",
                "timeout_s": 300,
                "cwd": "",
                "env_allowlist": list(_PICTURE_BOOK_ENV),
                "prompt": f"调用 StoryCraft 完成：{name}",
                "template": template,
                "auth_scope": "none",
                "source": "builtin",
            },
        )

    inputs_node = WorkflowNode(
        id="book-inputs", name="绘本参数", kind="script", ref="book-inputs",
        position={"x": 0.0, "y": 0.0}, depends_on=[],
        script_language="python",
        script_path=f"{SCRIPTS_PREFIX}/collect_inputs.py",
        timeout_s=60,
        cwd="",
        env_allowlist=[],
        meta={
            "script_language": "python",
            "script_path": f"{SCRIPTS_PREFIX}/collect_inputs.py",
            "timeout_s": 60,
            "cwd": "",
            "env_allowlist": [],
            "prompt": "在节点配置里定义运行参数；运行时由页面自动生成参数表单。",
            "template": "[绘本参数] {{input}}",
            "auth_scope": "none",
            "source": "builtin",
            "form_fields": [
                {"key": "idea", "label": "故事创意", "type": "textarea", "default": "小兔子在森林里种下一颗会发光的种子", "required": True},
                {"key": "character", "label": "主角名字", "type": "text", "default": "小兔", "required": True},
                {"key": "num_scenes", "label": "场景数量", "type": "number", "default": 4, "min": 1, "max": 30, "required": True},
                {"key": "image_service", "label": "图片服务", "type": "select", "default": "tongyi", "options": ["tongyi", "doubao"]},
                {"key": "image_size", "label": "图片尺寸", "type": "text", "default": "1104x1472"},
                {"key": "style", "label": "绘画风格", "type": "text", "default": "卡通"},
                {"key": "title", "label": "PDF 标题", "type": "text", "default": "小兔的魔法种子"},
                {"key": "author", "label": "作者", "type": "text", "default": "Mission"},
            ],
        },
    )
    nodes = [
        inputs_node,
        script_node(
            "config", "配置校验", "validate_config.py", 1, 0, ["book-inputs"],
            "[绘本配置] {{book-inputs}}",
        ),
        script_node(
            "story", "生成中文故事", "generate_story.py", 2, 0, ["config"],
            "[中文故事] 基于配置：{{config}}",
        ),
        WorkflowNode(
            id="story-review", name="人工确认故事", kind="human_gate", ref="story-review",
            position={"x": 780.0, "y": 0.0}, depends_on=["story"],
            meta={
                "prompt": "请确认中文故事与场景。修改后请重新生成插画，避免旧翻译污染。",
                "auth_scope": "none", "source": "builtin",
            },
        ),
        script_node(
            "illustrate", "翻译 / 提示词 / 插画", "generate_images.py", 4, 0, ["story-review"],
            "[插画生成] 基于已确认故事：{{story}}",
        ),
        script_node(
            "assets", "插画产物校验", "validate_assets.py", 5, 0, ["illustrate"],
            "[产物校验] 基于插画：{{illustrate}}",
        ),
        WorkflowNode(
            id="pdf-review", name="人工确认导出 PDF", kind="human_gate", ref="pdf-review",
            position={"x": 1560.0, "y": 0.0}, depends_on=["assets"],
            meta={
                "prompt": "请确认插画产物无占位图、内容适合儿童后再导出 PDF。",
                "auth_scope": "none", "source": "builtin",
            },
        ),
        script_node(
            "pdf", "导出双语 PDF", "compose_pdf.py", 7, 0, ["pdf-review"],
            "[PDF 导出] 基于产物清单：{{assets}}",
        ),
    ]
    edges = [
        WorkflowEdge(id=f"{dep}->{node.id}", source=dep, target=node.id)
        for node in nodes for dep in node.depends_on
    ]
    return WorkflowDefinition(version=1, name="绘本制作（StoryCraft）",
                              nodes=nodes, edges=edges)
