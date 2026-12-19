"""CLI agent 任务提交标记解析测试（WORKFLOW_TASK 协议）。"""
from app.services.agent_chat_service import (
    _extract_workflow_task, _is_task_request, _pick_workflow_id, _task_fallback,
)


def test_extract_workflow_task_parses_and_cleans():
    reply = (
        "收到，已提交后台任务。\n"
        '<<WORKFLOW_TASK>>{"workflow_id":"code-delivery","request":"用 frontend-design 重写 resume.html"}<</WORKFLOW_TASK>>'
    )
    cleaned, starts = _extract_workflow_task(reply)
    assert "WORKFLOW_TASK" not in cleaned
    assert "已提交后台任务" in cleaned
    assert len(starts) == 1
    assert starts[0]["workflow_id"] == "code-delivery"
    assert starts[0]["request"] == "用 frontend-design 重写 resume.html"


def test_extract_workflow_task_defaults_workflow_id():
    reply = '<<WORKFLOW_TASK>>{"request":"分析一下这段代码"}<</WORKFLOW_TASK>>'
    cleaned, starts = _extract_workflow_task(reply)
    assert cleaned == ""
    assert starts[0]["workflow_id"] == "default"


def test_extract_workflow_task_ignores_invalid_or_empty():
    assert _extract_workflow_task("普通回复，无标记") == ("普通回复，无标记", [])
    # 非法 JSON 忽略
    cleaned, starts = _extract_workflow_task("<<WORKFLOW_TASK>>not-json<</WORKFLOW_TASK>>")
    assert starts == []
    # 空 request 忽略
    cleaned, starts = _extract_workflow_task('<<WORKFLOW_TASK>>{"request":""}<</WORKFLOW_TASK>>')
    assert starts == []


def test_is_task_request():
    # 明确任务型：任务动词 + 产物名词
    assert _is_task_request("请帮我写一个 Python 脚本，计算斐波那契数列前20项")
    assert _is_task_request("用 frontend-design 重新写 resume.html")
    assert _is_task_request("生成一个数据分析报告")
    assert _is_task_request("把代码合并到 main 并上线")
    # 纯咨询：不触发
    assert not _is_task_request("什么是微服务架构？")
    assert not _is_task_request("解释一下这段代码为什么报错")
    assert not _is_task_request("聊聊你的看法")
    # 探索式澄清：即使含「做 + 小程序」也不触发工作流
    assert not _is_task_request("你知道我想做管家小程序，但是不知道怎么开始")
    # 只有动词或只有名词：不触发
    assert not _is_task_request("帮我修改一下")
    assert not _is_task_request("这段代码不错")


def test_pick_workflow_id():
    # 普通写脚本/生成页面/前端设计 → default（三节点自动闭环）
    assert _pick_workflow_id("利用技能/frontend-design 请重新写 resume.html") == "default"
    assert _pick_workflow_id("写一个 Python 脚本计算斐波那契") == "default"
    assert _pick_workflow_id("生成一个数据分析报告") == "default"
    # 明确合并/上线/发版 → code-delivery（含人工 gate）
    assert _pick_workflow_id("把代码合并到 main 并上线") == "code-delivery"
    assert _pick_workflow_id("审查后发版到生产环境") == "code-delivery"
    # agent-first：agent 给出的合法 workflow_id 是它的判定结果，直接尊重。
    assert _pick_workflow_id("根据附件简历把内容写入 resume.html", "code-delivery") == "code-delivery"
    assert _pick_workflow_id("分析洋河股份今天是否适合买入", "stock-investment") == "stock-investment"
    assert _pick_workflow_id("写一篇公众号文章", "wechat-article") == "wechat-article"
    # 只有缺失/非法声明才回落到服务端正则兜底。
    assert _pick_workflow_id("分析洋河股份今天是否适合买入", "bogus-id") == "stock-investment"
    assert _pick_workflow_id("写一篇公众号文章") == "wechat-article"


def test_task_fallback_covers_main_chat_without_adapter():
    """回归：主聊天窗口（agent_id 空、SDK 路径）任务型请求也必须走闭环。

    历史 bug：兜底被限制在 `if adapter_id` 分支内，未 @agent 的消息直接在聊天里
    输出完整 HTML 产物而不进事件中心。兜底必须对无 adapter 的路径同样生效。
    """
    msg = "利用技能/frontend-design 请重新写resume.html，并把结果反馈给我"
    starts, ack = _task_fallback(msg, [])
    assert len(starts) == 1
    assert starts[0]["workflow_id"] == "default"
    assert starts[0]["request"] == msg
    assert "后台工作流" in ack


def test_task_fallback_skips_when_start_exists():
    existing = [{"workflow_id": "default", "request": "already started", "group_id": ""}]
    starts, ack = _task_fallback("写一个 Python 脚本", existing)
    assert starts == existing
    assert ack == ""


def test_task_fallback_skips_consultation():
    starts, ack = _task_fallback("解释一下这段代码为什么报错", [])
    assert starts == []
    assert ack == ""


def test_task_fallback_skips_exploratory_clarification():
    starts, ack = _task_fallback("你知道我想做管家小程序，但是不知道怎么开始", [])
    assert starts == []
    assert ack == ""


def test_task_fallback_uses_delivery_workflow_for_release():
    starts, ack = _task_fallback("把代码合并到 main 并上线", [])
    assert starts[0]["workflow_id"] == "code-delivery"
    assert ack
