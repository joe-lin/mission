"""微信公众号 + 头条发布工作流：五阶段结构 / 脚本桥接 / 内置注册 / 封面复用。

所有测试都不触发真实公众号/头条发布或外部子进程（mock），保证无外部副作用。
"""
import json
from pathlib import Path

import pytest

from app.workflows import WECHAT_ARTICLE_ID, wechat_article_workflow


def test_definition_has_four_stages_in_order():
    definition = wechat_article_workflow()
    assert definition.version == 2
    assert [n.id for n in definition.nodes] == [
        "topic_article", "cover", "publish-gate", "layout", "toutiao"
    ]
    assert [n.name for n in definition.nodes] == [
        "选题文案（AgentFlow）", "出封面", "人工确认发布", "加字排版", "发布头条"
    ]
    assert definition.nodes[0].depends_on == []
    assert definition.nodes[1].depends_on == ["topic_article"]
    assert definition.nodes[2].depends_on == ["cover"]
    assert definition.nodes[3].depends_on == ["publish-gate"]
    assert definition.nodes[4].depends_on == ["publish-gate"]
    assert definition.nodes[2].kind == "human_gate"
    # 公众号发布失败不应阻断头条（两者是并行投递渠道）
    assert definition.nodes[3].meta["on_failure"] == "skip"
    assert {(e.source, e.target) for e in definition.edges} == {
        ("topic_article", "cover"),
        ("cover", "publish-gate"),
        ("publish-gate", "layout"),
        ("publish-gate", "toutiao"),
    }


def test_agentflow_and_script_kinds_and_params():
    definition = wechat_article_workflow()
    topic_article, cover, publish_gate, layout, toutiao = definition.nodes
    assert topic_article.kind == "agent_flow"
    assert topic_article.meta["engine"] == "agentflow"
    steps = topic_article.meta["steps"]
    assert [s["id"] for s in steps] == ["topic", "article"]
    assert all(s.get("prompt") and s.get("template") for s in steps)
    assert cover.kind == "script" and layout.kind == "script"
    assert toutiao.kind == "script"
    keys = {f["key"] for f in topic_article.meta["form_fields"]}
    assert {"direction", "audience", "style", "author", "publish_mode"} <= keys
    assert {"toutiao_headless", "toutiao_draft"} <= keys
    assert "network_write" in cover.meta["auth_scope"]
    assert "WECHAT_SKILL_ROOT" in layout.env_allowlist
    assert "TOUTIAO_PY" in toutiao.env_allowlist
    assert "TOUTIAO_PROFILE_DIR" in toutiao.env_allowlist


def test_script_files_exist():
    backend = Path(__file__).resolve().parents[1]
    for name in ("_common.py", "build_cover.py", "publish_article.py", "publish_toutiao.py"):
        p = backend / "app/workflows/wechat_article/scripts" / name
        assert p.is_file(), p


def test_common_extract_title():
    import importlib.util

    backend = Path(__file__).resolve().parents[1]
    spec = importlib.util.spec_from_file_location(
        "_wf_common", backend / "app/workflows/wechat_article/scripts/_common.py"
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert mod.extract_title("前言\n\n# 我的标题\n正文") == "我的标题"
    assert mod.extract_title("第一段话\n第二段") == "第一段话"
    assert mod.extract_title("", fallback="兜底") == "兜底"


@pytest.mark.asyncio
async def test_api_lists_wechat_article_builtin(app_client):
    r = await app_client.get("/api/v1/workflows")
    assert r.status_code == 200, r.text
    items = r.json()["data"]
    match = [w for w in items if w["workflow_id"] == WECHAT_ARTICLE_ID]
    assert match, [w["workflow_id"] for w in items]
    assert [n["name"] for n in match[0]["definition"]["nodes"]] == [
        "选题文案（AgentFlow）", "出封面", "人工确认发布", "加字排版", "发布头条"
    ]


@pytest.mark.asyncio
async def test_wechat_article_detail_endpoint(app_client):
    r = await app_client.get(f"/api/v1/workflows/{WECHAT_ARTICLE_ID}")
    assert r.status_code == 200, r.text
    data = r.json()["data"]
    assert data["workflow_id"] == WECHAT_ARTICLE_ID
    assert len(data["definition"]["edges"]) == 4


@pytest.mark.asyncio
async def test_dry_run_agentflow_uses_template_without_llm():
    """dry_run 下 AgentFlow step 只做模板替换，不发起 LLM。"""
    from agent.runtime.agentflow_executor import run_pipeline

    result = run_pipeline(
        steps=[
            {"id": "topic", "template": "[找选题] 方向：{{input}}"},
            {"id": "article", "template": "[写文案] 基于选题：{{topic}}"},
        ],
        inputs={"input": "Agent 工程实践", "direction": "多 worker 一致性"},
        mode="dry_run",
    )
    assert "[找选题] 方向：Agent 工程实践" in result["outputs"]["topic"]
    assert "[写文案] 基于选题：[找选题] 方向：Agent 工程实践" in result["outputs"]["article"]


def test_cover_text_matches_laya_style():
    """封面大字/小字按标题冒号拆分，对齐既有 Laya 技术分享封面风格。"""
    import importlib.util

    backend = Path(__file__).resolve().parents[1]
    spec = importlib.util.spec_from_file_location(
        "_build_cover", backend / "app/workflows/wechat_article/scripts/build_cover.py"
    )
    mod = importlib.util.module_from_spec(spec)
    # 脚本用同目录 _common 导入，注入后加载
    import sys
    sys.path.insert(0, str(backend / "app/workflows/wechat_article/scripts"))
    try:
        spec.loader.exec_module(mod)
    finally:
        sys.path.pop(0)

    assert mod.split_cover_text("Laya 技术分享：不生成文本，还能边用边学") == (
        "Laya 技术分享", "不生成文本，还能边用边学"
    )
    assert mod.split_cover_text(
        "Multica 拆解：把编码 Agent 变成团队共享员工，和 Orca 差在哪？"
    ) == ("Multica 技术分享", "把编码 Agent 变成团队共享员工，和 Orca 差在哪？")


def test_publish_reuses_pregenerated_cover(monkeypatch):
    """cover_path 存在时跳过内部封面生成，直接复制已有 PNG。"""
    import tempfile

    import tools.wechat_publisher as wp

    calls = []
    work = Path(tempfile.mkdtemp())
    fake_skill = work / "skill"
    (fake_skill / "scripts").mkdir(parents=True)
    cover = work / "my-cover.png"
    cover.write_bytes(b"png")
    monkeypatch.setattr(wp, "SKILL_ROOT", fake_skill)
    monkeypatch.setattr(wp.os.path, "exists", lambda p: True)

    def fake_run(cmd, step):
        calls.append(step)
        if step == "WeDraft 排版":
            render = fake_skill / "_work" / "render"
            render.mkdir(parents=True, exist_ok=True)
            (render / "body.html").write_text("<p>ok</p>", encoding="utf-8")
            return ""
        if step == "上传图片":
            (fake_skill / "scripts" / "_upload_results.json").write_text(
                json.dumps({"cover.png": {"media_id": "m1"}}), encoding="utf-8"
            )
            return ""
        return "stub"

    monkeypatch.setattr(wp, "_run", fake_run)
    result = wp.publish_wechat_oa(
        title="T", content="# T\n正文", mode="draft", cover_path=str(cover)
    )
    assert "草稿" in result
    assert "生成封面" not in calls, calls  # 复用外部封面，未内部再画
    assert (fake_skill / "_work" / "cover.png").read_bytes() == b"png"


def test_count_image_slots_matches_fix_script():
    """槽位识别与兼容化脚本一致：IMGPH / IMG 注释 / data:image 都算。"""
    import importlib.util

    import tools.wechat_publisher as wp

    assert wp._count_image_slots("<p>IMGPH0 IMGPH1</p>") == 2
    assert wp._count_image_slots('<p><!--IMG0--></p><p>&lt;!--IMG1--&gt;</p>') == 2
    assert wp._count_image_slots('<img src="data:image/png;base64,xxx">') == 1
    assert wp._count_image_slots("<p>纯文字，无图位</p>") == 0


def test_semantic_error_from_script_output():
    """脚本退出码 0 但 stdout JSON.result 带 ❌ 时，判为语义失败。"""
    from agent.runtime.workflow_engine import _semantic_error_from_output

    err = _semantic_error_from_output(
        json.dumps({"title": "T", "result": "❌ 发布失败：[微信兼容化] slots(0)!=URLs(1)"})
    )
    assert "发布失败" in err
    assert _semantic_error_from_output(json.dumps({"ok": False, "error": "boom"})) == "boom"
    assert _semantic_error_from_output(json.dumps({"result": "✅ 已存入草稿箱"})) == ""
    assert _semantic_error_from_output("not json") == ""


def test_publish_ignores_extra_images_when_no_slots(monkeypatch):
    """正文无图位时忽略传入的 body_images，避免 slots(0)!=URLs(1) 发布失败。"""
    import tempfile

    import tools.wechat_publisher as wp

    work = Path(tempfile.mkdtemp())
    fake_skill = work / "skill"
    (fake_skill / "scripts").mkdir(parents=True)
    cover = work / "cover.png"
    cover.write_bytes(b"cover")
    extra = work / "extra.png"
    extra.write_bytes(b"extra")
    monkeypatch.setattr(wp, "SKILL_ROOT", fake_skill)
    monkeypatch.setattr(wp.os.path, "exists", lambda p: True)

    seen = {}

    def fake_run(cmd, step):
        if step == "WeDraft 排版":
            render = fake_skill / "_work" / "render"
            render.mkdir(parents=True, exist_ok=True)
            (render / "body.html").write_text("<p>Rust 与 Python 正文，无图位</p>", encoding="utf-8")
            return ""
        if step == "上传图片":
            seen["upload_cmd"] = list(cmd)
            (fake_skill / "scripts" / "_upload_results.json").write_text(
                json.dumps({"cover.png": {"media_id": "m0"}}), encoding="utf-8"
            )
            return ""
        if step == "微信兼容化":
            seen["fix_cmd"] = list(cmd)
            return ""
        return "stub"

    monkeypatch.setattr(wp, "_run", fake_run)
    result = wp.publish_wechat_oa(
        title="Rust 与 Python", content="# Rust 与 Python\n正文", mode="draft",
        cover_path=str(cover), body_images=[str(extra)],
    )
    assert "草稿" in result
    # 未上传多余的正文图、未传 --image-names
    assert "extra.png" not in " ".join(seen["upload_cmd"])
    assert "--image-names" not in seen["fix_cmd"]
    assert not list((fake_skill / "_work").glob("imgph_*"))


def test_publish_drops_mermaid_when_rendered_as_code_block(monkeypatch):
    """mermaid 被 WeDraft 渲染成 <pre>（无图槽）时不注入 PNG，避免 slots(0)!=URLs(1)。

    对应线上失败案例：Rust 与 Python 文章里的 mermaid 经 WeDraft 渲染成代码块，
    但 publish_wechat_oa 仍上传 mermaid_0.png 并 --image-names，兼容化审计失败。
    """
    import tempfile

    import tools.wechat_publisher as wp

    work = Path(tempfile.mkdtemp())
    fake_skill = work / "skill"
    (fake_skill / "scripts").mkdir(parents=True)
    cover = work / "cover.png"
    cover.write_bytes(b"cover")
    monkeypatch.setattr(wp, "SKILL_ROOT", fake_skill)
    monkeypatch.setattr(wp.os.path, "exists", lambda p: True)

    seen = {}

    def fake_run(cmd, step):
        if step == "WeDraft 排版":
            render = fake_skill / "_work" / "render"
            render.mkdir(parents=True, exist_ok=True)
            # mermaid 被渲染成代码块，而非 <!--IMG0--> 槽位
            (render / "body.html").write_text("<pre>graph TD</pre><p>正文</p>", encoding="utf-8")
            return ""
        if step == "渲染 Mermaid":
            mdir = fake_skill / "_work" / "_mermaid"
            mdir.mkdir(parents=True, exist_ok=True)
            (mdir / "mermaid_0.png").write_bytes(b"mermaid")
            return ""
        if step == "上传图片":
            seen["upload_cmd"] = list(cmd)
            (fake_skill / "scripts" / "_upload_results.json").write_text(
                json.dumps({"cover.png": {"media_id": "m0"}}), encoding="utf-8"
            )
            return ""
        if step == "微信兼容化":
            seen["fix_cmd"] = list(cmd)
            return ""
        return "stub"

    monkeypatch.setattr(wp, "_run", fake_run)
    content = "# T\n正文\n\n```mermaid\ngraph TD\n A-->B\n```\n"
    result = wp.publish_wechat_oa(title="T", content=content, mode="draft", cover_path=str(cover))
    assert "草稿" in result
    assert "--image-names" not in seen["fix_cmd"], seen["fix_cmd"]
    assert "mermaid_0.png" not in " ".join(seen["upload_cmd"])


def test_publish_uploads_body_images_in_order(monkeypatch):
    """正文 IMGPH 槽位的图片按给定顺序上传并注入（Multica 案例的 3 图场景）。"""
    import tempfile

    import tools.wechat_publisher as wp

    calls = []
    work = Path(tempfile.mkdtemp())
    fake_skill = work / "skill"
    (fake_skill / "scripts").mkdir(parents=True)
    cover = work / "cover.png"
    cover.write_bytes(b"cover")
    images = []
    for i in range(3):
        p = work / f"fig{i}.png"
        p.write_bytes(f"img{i}".encode())
        images.append(str(p))
    monkeypatch.setattr(wp, "SKILL_ROOT", fake_skill)
    monkeypatch.setattr(wp.os.path, "exists", lambda p: True)

    def fake_run(cmd, step):
        calls.append((step, list(cmd)))
        if step == "WeDraft 排版":
            render = fake_skill / "_work" / "render"
            render.mkdir(parents=True, exist_ok=True)
            (render / "body.html").write_text("<p>IMGPH0 IMGPH1 IMGPH2</p>", encoding="utf-8")
            return ""
        if step == "上传图片":
            (fake_skill / "scripts" / "_upload_results.json").write_text(
                json.dumps({
                    "cover.png": {"media_id": "m0"},
                    "imgph_0.png": {"media_id": "m1"},
                    "imgph_1.png": {"media_id": "m2"},
                    "imgph_2.png": {"media_id": "m3"},
                }), encoding="utf-8"
            )
            return ""
        return "stub"

    monkeypatch.setattr(wp, "_run", fake_run)
    result = wp.publish_wechat_oa(
        title="T", content="# T\nIMGPH0 IMGPH1 IMGPH2", mode="draft",
        cover_path=str(cover), body_images=images,
    )
    assert "草稿" in result
    # 3 张内嵌图已复制到 work 且顺序为 imgph_0/1/2
    for i in range(3):
        assert (fake_skill / "_work" / f"imgph_{i}.png").is_file()
    # 兼容化命令带上了按序的 --image-names
    fix_cmd = next(cmd for step, cmd in calls if step == "微信兼容化")
    assert fix_cmd[fix_cmd.index("--image-names") + 1:] == [
        "imgph_0.png", "imgph_1.png", "imgph_2.png"
    ]


def test_toutiao_adapter_builds_args_and_cleans_temp(monkeypatch):
    """头条适配器：正文落盘、封面/无头/草稿参数透传，临时正文文件随发布清理。"""
    import tempfile

    import tools.toutiao_publisher as tp

    cover = Path(tempfile.mkdtemp()) / "cover.png"
    cover.write_bytes(b"png")
    seen = {}

    def fake_run(args, step, timeout_s=180):
        seen["args"] = [str(a) for a in args]
        seen["body"] = Path(args[args.index("--content-file") + 1]).read_text(encoding="utf-8")
        return "✅ 发布成功"

    monkeypatch.setattr(tp, "_run", fake_run)
    monkeypatch.setattr(tp, "get_article_url", lambda *a, **k: "https://www.toutiao.com/item/123/")

    result = tp.publish_to_toutiao(
        title="T", content="# T\n正文", cover_path=str(cover),
        headless=True, allow_duplicate=True, draft=True,
        mermaid_pngs=["/tmp/m.png"],
    )
    assert "https://www.toutiao.com/item/123/" in result
    args = seen["args"]
    assert args[args.index("--title") + 1] == "T"
    assert args[args.index("--cover") + 1] == str(cover)
    for flag in ("--headless", "--allow-duplicate", "--draft"):
        assert flag in args
    assert args[args.index("--mermaid-pngs") + 1] == "/tmp/m.png"
    assert seen["body"] == "# T\n正文"
    assert not Path(args[args.index("--content-file") + 1]).exists()


def test_toutiao_adapter_auto_renders_mermaid(monkeypatch):
    """正文含 mermaid 且未传 PNG 时，自动渲染并把 PNG 传给头条脚本。"""
    import tempfile

    import tools.toutiao_publisher as tp

    body = "# T\n\n```mermaid\nflowchart LR\n A-->B\n```\n"
    seen = {}

    def fake_resolve(text, pngs):
        seen["called"] = True
        return text, ["/tmp/auto_mermaid_0.png"], None  # 模拟渲染成功

    def fake_run(args, step, timeout_s=180):
        seen["args"] = [str(a) for a in args]
        return "✅ 发布成功"

    monkeypatch.setattr(tp, "_resolve_mermaid", fake_resolve)
    monkeypatch.setattr(tp, "_run", fake_run)
    monkeypatch.setattr(tp, "get_article_url", lambda *a, **k: "")

    tp.publish_to_toutiao(title="T", content=body)
    assert seen.get("called") is True
    args = seen["args"]
    assert args[args.index("--mermaid-pngs") + 1] == "/tmp/auto_mermaid_0.png"


def test_toutiao_adapter_downgrades_mermaid_when_render_fails(monkeypatch):
    """渲染失败时 mermaid 块降级为 ```text，头条守卫不会拦截。"""
    import subprocess

    import tools.toutiao_publisher as tp

    # 强制渲染子进程失败，确定性走降级路径（不依赖真实 playwright 环境）。
    def fake_subprocess(*args, **kwargs):
        raise RuntimeError("render unavailable")

    monkeypatch.setattr(tp.subprocess, "run", fake_subprocess)
    # 指向真实存在的文件，使 is_file() 通过，从而进入渲染分支再失败降级。
    monkeypatch.setattr(tp, "RENDER_MERMAID_SCRIPT", Path(__file__))

    body = "# T\n\n```mermaid\nflowchart LR\n A-->B\n```\n"
    out_body, pngs, tmp = tp._resolve_mermaid(body, [])
    assert pngs == []
    assert "```mermaid" not in out_body
    assert "```text" in out_body
    assert "flowchart LR" in out_body  # 图源码保留供读者阅读
    if tmp:
        tp.shutil.rmtree(tmp, ignore_errors=True)


def test_toutiao_adapter_returns_semantic_failure(monkeypatch):
    """头条适配器：❌ 结果原样返回，且不再调用取链接（由节点判失败）。"""
    import tools.toutiao_publisher as tp

    monkeypatch.setattr(
        tp, "_run", lambda args, step, timeout_s=180: "❌ [发布头条] 登录态失效"
    )

    def fail_url(*a, **k):
        raise AssertionError("发布失败时不应再取链接")

    monkeypatch.setattr(tp, "get_article_url", fail_url)
    assert tp.publish_to_toutiao(title="T", content="正文").startswith("❌")


def test_publish_toutiao_script_raises_on_semantic_failure(monkeypatch):
    """发布头条脚本：结果带 ❌ 时主动 raise，避免 exit 0 被引擎误判成功。"""
    import importlib.util
    import sys
    import tempfile

    import tools.toutiao_publisher as tp

    backend = Path(__file__).resolve().parents[1]
    scripts = backend / "app/workflows/wechat_article/scripts"
    sys.path.insert(0, str(scripts))
    try:
        spec = importlib.util.spec_from_file_location(
            "_publish_toutiao_script", scripts / "publish_toutiao.py"
        )
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
    finally:
        sys.path.pop(0)

    cover = Path(tempfile.mkdtemp()) / "cover.png"
    cover.write_bytes(b"png")
    monkeypatch.setattr(mod, "read_input", lambda: {
        "article": "# T\n正文",
        "cover": {"cover_path": str(cover)},
        "direction": "兜底标题",
    })
    monkeypatch.setattr(tp, "publish_to_toutiao", lambda **k: "❌ 头条发布失败：登录态失效")
    with pytest.raises(RuntimeError, match="头条发布失败"):
        mod.main()


def test_publish_toutiao_adapter_import_under_engine_pythonpath():
    """回归：脚本子进程 PYTHONPATH=backend，必须能导入头条适配器。

    引擎 _script_env 只注入 backend 到 PYTHONPATH（不含 backend/agent），
    故脚本里必须写 `from agent.tools import toutiao_publisher`（触发 agent
    包 __init__ 补路径），不能写 `from tools import ...`（子进程会 ModuleNotFoundError）。
    用干净子进程复现引擎环境，避免测试进程已导入 agent 包掩盖问题。
    """
    import os
    import subprocess
    import sys

    backend = Path(__file__).resolve().parents[1]
    script = backend / "app/workflows/wechat_article/scripts/publish_toutiao.py"
    env = {
        "PATH": os.environ.get("PATH", ""),
        "LANG": os.environ.get("LANG", ""),
        "PYTHONIOENCODING": "utf-8",
        "PYTHONPATH": str(backend),
    }
    code = (
        "import ast, pathlib, sys\n"
        "p = pathlib.Path(sys.argv[1])\n"
        "tree = ast.parse(p.read_text(encoding='utf-8'))\n"
        "stmts = [ast.unparse(n) for n in ast.walk(tree)\n"
        "         if isinstance(n, ast.ImportFrom) and 'toutiao_publisher' in ast.unparse(n)]\n"
        "assert stmts, 'no toutiao_publisher import found'\n"
        "exec('\\n'.join(stmts))\n"
        "print('OK')\n"
    )
    proc = subprocess.run(
        [sys.executable, "-c", code, str(script)],
        cwd=str(backend), env=env, capture_output=True, text=True, timeout=60,
    )
    assert proc.returncode == 0, proc.stderr
    assert "OK" in proc.stdout
