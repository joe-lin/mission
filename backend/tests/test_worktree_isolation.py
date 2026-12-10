"""副作用 worktree 隔离：创建/收集 diff/清理 + diff 审查审计。"""
import subprocess

import pytest

from app.services import diff_review_service, worktree_service


@pytest.fixture
def git_repo(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.email", "t@e.st"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.name", "Test"], cwd=repo, check=True)
    (repo / "seed.txt").write_text("v1\n", encoding="utf-8")
    subprocess.run(["git", "add", "."], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-qm", "init"], cwd=repo, check=True)
    return repo


def test_create_collect_cleanup(git_repo):
    assert worktree_service.is_git_repo(str(git_repo)) is True
    assert worktree_service.create(str(git_repo), isolate=False)["enabled"] is False

    wt = worktree_service.create(str(git_repo), isolate=True)
    assert wt["enabled"] is True
    wt_path = __import__("pathlib").Path(wt["path"])
    try:
        (wt_path / "seed.txt").write_text("v2\n", encoding="utf-8")
        (wt_path / "new.txt").write_text("added\n", encoding="utf-8")
        snap = worktree_service.collect(wt)
        assert "-v1" in snap["diff"] and "+v2" in snap["diff"]
        assert "new.txt" in snap["files"]
        # 源仓库未被直接改动
        assert (git_repo / "seed.txt").read_text(encoding="utf-8") == "v1\n"
    finally:
        worktree_service.cleanup(wt)
    assert not wt["path"] or not __import__("pathlib").Path(wt["path"]).exists()


@pytest.mark.asyncio
async def test_diff_review_adopt_and_discard(app_client):
    from models import AsyncSessionFactory
    from app.repositories import event_action_repo, event_repo

    event_id = "diff-review-e2e"
    async with AsyncSessionFactory() as session:
        await event_repo.append_event(
            session, event_id=event_id, source="webhook", type="task",
            subject="diff review", tx="test", status="done",
        )
        await session.commit()

    r = await app_client.post(f"/api/v1/event-inbox/{event_id}/diff-review", json={
        "decision": "discard", "reason": "不需要", "approver_ref": "joe",
    })
    assert r.status_code == 200, r.text
    assert r.json()["data"]["ok"] is True

    r = await app_client.post(f"/api/v1/event-inbox/{event_id}/diff-review", json={
        "decision": "adopt", "patch": "", "approver_ref": "joe",
    })
    assert r.status_code == 200 and r.json()["data"]["ok"] is False

    r = await app_client.get(f"/api/v1/event-inbox/{event_id}/timeline")
    reviews = [e for e in r.json()["data"]["events"] if e["action"] == "diff_review"]
    assert len(reviews) == 2
    assert {e["detail"]["decision"] for e in reviews} == {"adopt", "discard"}

    from sqlalchemy import text
    async with AsyncSessionFactory() as session:
        await session.execute(text("DELETE FROM audit_log WHERE event_id = :e"), {"e": event_id})
        await session.execute(text("DELETE FROM event WHERE event_id = :e"), {"e": event_id})
        await session.commit()


def test_apply_patch_to_repo(git_repo):
    patch = subprocess.run(
        ["git", "diff"], cwd=git_repo, capture_output=True, text=True,
    ).stdout
    (git_repo / "seed.txt").write_text("v2\n", encoding="utf-8")
    diff = subprocess.run(
        ["git", "diff"], cwd=git_repo, capture_output=True, text=True,
    ).stdout
    (git_repo / "seed.txt").write_text("v1\n", encoding="utf-8")
    assert diff
    out = diff_review_service.apply_patch(str(git_repo), diff)
    assert out["ok"] is True
    assert (git_repo / "seed.txt").read_text(encoding="utf-8") == "v2\n"
