"""Agent 创建自动化任务：时间解析、工具捕获、意图识别、manifest 与 dispatcher。"""
import re

from agent.runtime import intent_rules, tool_registry
# 项目统一用 tools.* 命名空间（agent/__init__.py 把 agent/ 加入 sys.path）；
# 用 agent.tools.* 会创建另一模块实例，contextvar 不共享。
from tools import chat_tools, timer_tool


def test_parse_due_at_daily_and_absolute(monkeypatch):
    # 生产容器 TZ=Asia/Shanghai：口语「每天9点」= 北京 09:00 = UTC 01:00。
    monkeypatch.setenv("TZ", "Asia/Shanghai")
    due, interval = timer_tool.parse_due_at(due_at_text="每天9点")
    assert re.match(r"^\d{4}-\d{2}-\d{2} 01:00:00$", due)
    assert interval == 86400

    due, interval = timer_tool.parse_due_at(due_at_text="每天 9:30")
    assert due.endswith("01:30:00")
    assert interval == 86400

    # 标准格式是前端 toUtcStamp 写入的 UTC 串，保持原样不再二次换算。
    due, interval = timer_tool.parse_due_at(due_at="2026-12-21 09:00:00")
    assert due == "2026-12-21 09:00:00"
    assert interval == 0

    due, interval = timer_tool.parse_due_at(due_at_text="1小时后提醒我")
    assert due and interval == 0  # 相对时间，一次性

    assert timer_tool.parse_due_at(due_at_text="随便什么")[0] == ""


def test_timer_capture_and_dispatch():
    token = timer_tool.start_capture()
    try:
        out = timer_tool.create_timer("生成日报", due_at_text="每天9点")
        assert "已提交" in out
        out2 = chat_tools.dispatch_chat_tool(
            "create_automation", {"prompt": "拉数据", "due_at_text": "每天 9:30"}
        )
        assert "已提交" in out2
        items = timer_tool.drain_capture(token)
    finally:
        timer_tool.drain_capture(token)
    assert len(items) == 2
    assert items[0]["kind"] == "schedule"
    assert items[0]["prompt"] == "生成日报"
    assert items[0]["interval_s"] == 86400
    assert items[1]["prompt"] == "拉数据"


def test_create_timer_requires_prompt_and_time():
    token = timer_tool.start_capture()
    try:
        assert "失败" in timer_tool.create_timer("", due_at_text="每天9点")
        assert "失败" in timer_tool.create_timer("提醒我", due_at_text="")
    finally:
        timer_tool.drain_capture(token)


def test_is_timer_request_and_not_workflow():
    assert intent_rules.is_timer_request("帮我创建一个每天9点执行的自动化任务")
    assert intent_rules.is_timer_request("一小时后提醒我开会")
    assert intent_rules.is_timer_request("每隔30分钟拉取一次数据")
    assert not intent_rules.is_timer_request("写一个登录页面")
    # 定时请求不应被规则层派发到工作流。
    wid, _, reason = intent_rules.match_workflow("帮我创建一个每天9点执行的自动化任务")
    assert wid == ""
    assert "timer" in reason


def test_timer_create_manifest_and_dispatch_registered():
    manifest = tool_registry.get_manifest("timer_create", "tool")
    assert manifest is not None and manifest.enabled
    assert tool_registry.validate_declared(["timer_create"], []) == []
    assert timer_tool.TIMER_TOOL in chat_tools.CHAT_TOOLS
