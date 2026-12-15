"""default 工作流 · 产物落盘脚本测试。"""
from app.workflows.default_task.materialize import (
    materialize, pick_code, pick_filename,
)


def test_pick_filename_from_request():
    assert pick_filename("利用技能/frontend-design 请重新写resume.html，并把结果反馈给我") == "resume.html"
    assert pick_filename("写一个 fib.py 脚本") == "fib.py"
    assert pick_filename("生成一份数据分析报告") == ""


def test_pick_filename_never_returns_path():
    # 即便请求里出现路径，也只取 basename，落盘始终限制在工作目录内。
    assert pick_filename("写到 ../../etc/config.json") == "config.json"


def test_pick_filename_when_followed_by_cjk():
    """文件名后紧跟中文时仍能提取（旧 \b 边界在中文前失效导致落盘跳过）。"""
    assert pick_filename("保持样式不变，把简历内容写入resume.html的内容项里。") == "resume.html"
    assert pick_filename("把内容写进 index.html里去") == "index.html"
    # 仍不能误匹配更长扩展名
    assert pick_filename("写入resume.htmlx 文件") == ""


def test_pick_code_prefers_longest_block_and_bare_html():
    source = (
        "说明文字\n```python\nprint(1)\n```\n"
        "```html\n<html><body>long</body></html>\n```\n"
    )
    language, code = pick_code(source)
    assert language == "html"
    assert "long" in code
    language2, code2 = pick_code("<!DOCTYPE html><html><body>bare</body></html>")
    assert language2 == "html"
    assert "bare" in code2


def test_pick_html_ignores_longer_python_generator():
    generator = "```python\n" + ("# 生成 HTML 的脚本\n" * 40) + "HTML_TMPL = '<html>...'</html>\n```"
    page = "```html\n<!doctype html><html><body>RESUME</body></html>\n```"
    language, code = pick_code(generator + "\n" + page, "resume.html")
    assert language == "html"
    assert "<body>RESUME</body>" in code
    assert "HTML_TMPL" not in code


def test_materialize_skips_python_script_for_html_target(tmp_path):
    result = materialize(
        {"request": "重写 resume.html", "execute": "```python\nprint('<html></html>')\n```"},
        tmp_path,
    )
    assert result["status"] == "skipped"
    assert not (tmp_path / "resume.html").exists()


def test_pick_code_respects_python_target():
    source = "```html\n<html>long page</html>\n```\n```python\nprint('fib')\n```"
    language, code = pick_code(source, "fib.py")
    assert language == "python"
    assert "fib" in code


def test_materialize_writes_html_to_base_dir(tmp_path):
    request = "利用技能/frontend-design 请重新写resume.html，并把结果反馈给我"
    execute = "下面是完整页面：\n```html\n<!doctype html>\n<html><body>RESUME</body></html>\n```\n"
    result = materialize({"request": request, "execute": execute}, tmp_path)
    assert result["status"] == "written"
    assert result["filename"] == "resume.html"
    assert (tmp_path / "resume.html").read_text(encoding="utf-8") == (
        "<!doctype html>\n<html><body>RESUME</body></html>"
    )
    assert result["bytes"] > 0
    assert result["sha256"]


def test_materialize_skips_without_filename(tmp_path):
    result = materialize(
        {"request": "生成一份数据分析报告", "execute": "```md\n# 报告\n```"}, tmp_path
    )
    assert result["status"] == "skipped"
    assert not (tmp_path / "report.md").exists()


def test_materialize_skips_without_code_block(tmp_path):
    result = materialize({"request": "重写 resume.html", "execute": "我建议用深色主题"}, tmp_path)
    assert result["status"] == "skipped"
    assert "代码块" in result["reason"]
