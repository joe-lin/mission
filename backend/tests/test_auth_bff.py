"""Logto BFF 骨架回归测试：异步 SDK 必须 await；关闭认证时保持向后兼容。"""
import pytest

from app.api.v1 import auth as auth_module
from app.core.errors import AppError
from dependencies import get_current_user


class _Claims:
    sub = "logto-sub-1"
    name = "Joe"
    username = "joe"
    email = "joe@example.com"
    picture = ""
    organizations = []
    organization_roles = []


class _FakeClient:
    def __init__(self):
        self.callback_uri = ""
        self.access_token_called = False
        self.resource = None

    async def handleSignInCallback(self, uri):
        self.callback_uri = uri

    def getIdTokenClaims(self):
        return _Claims()

    async def getAccessToken(self, resource=""):
        self.access_token_called = True
        self.resource = resource
        return "access-token-abc"


@pytest.mark.asyncio
async def test_callback_awaits_access_token(monkeypatch):
    client = _FakeClient()
    session = {"user": None}
    monkeypatch.setattr(auth_module, "_client", lambda sid: client)
    monkeypatch.setattr(auth_module, "sid_from_request", lambda req: "sid-1")
    monkeypatch.setattr(auth_module, "session_from_request", lambda req: session)
    monkeypatch.setattr(auth_module, "set_cookie", lambda resp, sid: None)

    callback_uri = "http://127.0.0.1:8000/api/v1/auth/callback?code=c&state=s"

    class _Request:
        url = callback_uri

    resp = await auth_module.callback(_Request())

    assert client.callback_uri == callback_uri
    assert client.access_token_called is True
    assert client.resource == auth_module.LOGTO_RESOURCE_INDICATOR
    assert session["user"]["actor_ref"] == "user:logto-sub-1"
    assert session["user"]["has_api_token"] is True
    assert resp.status_code == 302


@pytest.mark.asyncio
async def test_me_without_cookie_is_unauthenticated(monkeypatch):
    monkeypatch.setattr(auth_module, "AUTH_ENABLED", False)

    class _Request:
        cookies = {}

    result = await auth_module.me(_Request())
    assert result == {
        "code": 0,
        "data": {
            "authenticated": False, "user": None, "auth_enabled": False,
            # 认证关闭时不下发密码管理入口，前端自动隐藏。
            "account_password_url": "", "forgot_password_url": "",
        },
        "message": "ok",
    }


@pytest.mark.asyncio
async def test_me_reports_auth_enabled(monkeypatch):
    monkeypatch.setattr(auth_module, "AUTH_ENABLED", True)

    class _Request:
        cookies = {}

    result = await auth_module.me(_Request())
    assert result["data"]["auth_enabled"] is True
    assert result["data"]["authenticated"] is False


@pytest.mark.asyncio
async def test_me_exposes_password_urls(monkeypatch):
    """开启认证时下发 Logto 改密码/忘记密码入口，前端不硬编码域名。"""
    monkeypatch.setattr(auth_module, "AUTH_ENABLED", True)
    monkeypatch.setattr(auth_module, "LOGTO_ACCOUNT_PASSWORD_URL", "https://auth.example.com/account/password?redirect=x")
    monkeypatch.setattr(auth_module, "LOGTO_FORGOT_PASSWORD_URL", "https://auth.example.com/forgot-password")

    class _Request:
        cookies = {}

    data = (await auth_module.me(_Request()))["data"]
    assert data["account_password_url"].startswith("https://auth.example.com/account/password")
    assert data["forgot_password_url"] == "https://auth.example.com/forgot-password"


@pytest.mark.asyncio
async def test_get_current_user_compat_and_guard(monkeypatch):
    import dependencies

    class _State:
        pass

    class _Request:
        cookies = {}
        state = _State()

    req = _Request()

    monkeypatch.setattr(dependencies, "AUTH_ENABLED", False)
    assert await get_current_user(req) is None

    monkeypatch.setattr(dependencies, "AUTH_ENABLED", True)
    monkeypatch.setattr(dependencies, "session_from_request", lambda r: None)
    with pytest.raises(AppError) as exc:
        await get_current_user(req)
    assert exc.value.http_status == 401
