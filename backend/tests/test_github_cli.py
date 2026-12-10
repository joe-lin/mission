"""第4步：GitHub comment 触发 + 回写，CLI API 端到端。"""
import pytest

from app.services import github_reply_service
from app.sources.builtin_github import GithubSource


def _comment_payload(body: str) -> dict:
    return {
        "action": "created",
        "repository": {"full_name": "acme/mission"},
        "issue": {
            "number": 42, "title": "修复登录超时", "body": "详情",
            "html_url": "https://github.com/acme/mission/issues/42",
        },
        "comment": {
            "body": body,
            "html_url": "https://github.com/acme/mission/issues/42#issuecomment-1",
        },
    }


def test_github_comment_mission_command_only():
    source = GithubSource()
    headers = {"x-github-event": "issue_comment"}
    cfg = {"repos": {"acme/mission": 7}}

    out = source.normalize(
        headers=headers, body=_comment_payload("/mission 修复登录超时"),
        secret="", config=cfg,
    )
    assert len(out) == 1
    assert out[0].type == "issue_comment.mission"
    assert out[0].extra["mission_command"] == "修复登录超时"
    assert out[0].subject == "acme/mission Issue #42"
    # 正文不进 summary/detail
    assert "修复登录超时" not in (out[0].summary + out[0].detail)

    assert source.normalize(
        headers=headers, body=_comment_payload("普通评论"), secret="", config=cfg,
    ) == []


def test_comment_url_whitelist():
    assert github_reply_service._comment_url("acme/mission", 42).endswith("/issues/42/comments")
    assert github_reply_service._comment_url("a/b/c", 1) == ""
    assert github_reply_service._comment_url("", 1) == ""
    assert github_reply_service._comment_url("a/b", "abc") == ""
    assert github_reply_service._comment_url("a/b", -1) == ""


def test_post_comment_skips_without_token(monkeypatch):
    monkeypatch.setattr(github_reply_service.settings, "github_token", "")
    out = github_reply_service.post_comment(repo="acme/mission", number=1, body="hi")
    assert out["skipped"] is True


@pytest.mark.asyncio
async def test_cli_api_endpoints(app_client, monkeypatch):
    import settings
    monkeypatch.setattr(settings, "agent_run_token", "")

    r = await app_client.get("/api/v1/cli/events", params={"status": "all"})
    assert r.status_code == 200, r.text

    r = await app_client.post("/api/v1/cli/events/nonexistent/approve", json={
        "action_type": "deploy", "decision": "approved",
    })
    assert r.status_code == 200
    assert r.json()["data"]["ok"] is False


@pytest.mark.asyncio
async def test_cli_token_guard(app_client, monkeypatch):
    import settings
    monkeypatch.setattr(settings, "agent_run_token", "secret-token")
    r = await app_client.get("/api/v1/cli/events")
    assert r.status_code == 401

    r = await app_client.get("/api/v1/cli/events", headers={"X-Agent-Token": "secret-token"})
    assert r.status_code == 200
