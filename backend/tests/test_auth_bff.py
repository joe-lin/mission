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
async def test_callback_reads_scopes_from_api_resource_access_token(monkeypatch):
    """Logto 组织角色 scope 在 API Resource access token 中，不在 ID token 中。"""
    class _AccessClaims:
        scope = "config:global tool:call approval:revoke"

    class _ScopedClient(_FakeClient):
        async def getAccessTokenClaims(self, resource=""):
            assert resource == auth_module.LOGTO_RESOURCE_INDICATOR
            return _AccessClaims()

    client = _ScopedClient()
    session = {"user": None}
    monkeypatch.setattr(auth_module, "_client", lambda sid: client)
    monkeypatch.setattr(auth_module, "sid_from_request", lambda req: "sid-1")
    monkeypatch.setattr(auth_module, "session_from_request", lambda req: session)
    monkeypatch.setattr(auth_module, "set_cookie", lambda resp, sid: None)

    class _Request:
        url = "http://127.0.0.1:8000/api/v1/auth/callback?code=c&state=s"

    await auth_module.callback(_Request())
    assert set(session["user"]["scopes"]) == {"config:global", "tool:call", "approval:revoke"}


def test_client_requests_org_role_scopes(monkeypatch):
    """LogtoConfig 必须申请组织 scope 与 permissions.yaml 声明的 API Resource scopes。"""
    import sys
    import types

    from app.core.policy import load_permissions

    captured = {}

    class _FakeConfig:
        def __init__(self, **kwargs):
            captured.update(kwargs)

    class _FakeClient:
        def __init__(self, config, storage=None):
            self.config = config

    fake_logto = types.ModuleType("logto")
    fake_logto.LogtoClient = _FakeClient
    fake_logto.LogtoConfig = _FakeConfig
    monkeypatch.setitem(sys.modules, "logto", fake_logto)

    auth_module._client("sid-test")

    scopes = captured.get("scopes") or []
    assert "urn:logto:scope:organizations" in scopes
    assert "urn:logto:scope:organization_roles" in scopes
    declared = set(load_permissions()["scopes"])
    assert declared <= set(scopes)
    assert len(declared) == 11


def test_claims_to_user_extracts_admin_role():
    class _AdminClaims(_Claims):
        organization_roles = [
            {"organization_id": "org1", "role_name": "user"},
            {"organization_id": "org1", "role_name": "admin"},
        ]

    admin_user = auth_module._claims_to_user(_AdminClaims())
    assert admin_user["is_admin"] is True
    assert admin_user["roles"] == ["user", "admin"]

    normal_user = auth_module._claims_to_user(_Claims())
    assert normal_user["is_admin"] is False
    assert normal_user["roles"] == []


def test_claims_to_user_extracts_admin_from_org_keyed_dict():
    """本租户实际下发格式：[{<org_id>: <role_name>}]（键是组织 ID）。"""
    class _OrgKeyedClaims(_Claims):
        organization_roles = [{"g2c13pq3uof": "admin"}]

    user = auth_module._claims_to_user(_OrgKeyedClaims())
    assert user["is_admin"] is True
    assert user["roles"] == ["admin"]
    assert user["organization_roles"] == [{"g2c13pq3uof": "admin"}]


def test_claims_to_user_extracts_admin_from_colon_string():
    """本租户实际下发格式：['<org_id>:admin']（org id 与角色名冒号拼接）。"""
    class _ColonClaims(_Claims):
        organization_roles = ["g2cj13pq3uof:admin"]

    user = auth_module._claims_to_user(_ColonClaims())
    assert user["is_admin"] is True
    assert user["roles"] == ["admin"]
    assert user["organization_roles"] == ["g2cj13pq3uof:admin"]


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


@pytest.mark.asyncio
async def test_switch_account_redirects_to_sign_in(monkeypatch):
    """切换账户：撤销会话并回跳登录页，而不是落回应用首页。"""

    class _FakeSwitchClient:
        def __init__(self):
            self.signed_out_url = ""

        async def signOut(self, url):
            self.signed_out_url = url
            return "https://auth.example.com/oidc/session/end?post_logout_redirect_uri=x"

    client = _FakeSwitchClient()
    monkeypatch.setattr(auth_module, "_client", lambda _sid: client)
    monkeypatch.setattr(auth_module, "LOGTO_BASE_URL", "https://auth.example.com")

    class _State:
        principal = None

    class _Request:
        cookies = {}
        state = _State()

    response = await auth_module.switch_account(_Request())
    assert response.status_code == 302
    # 302 落点是 Logto end-session 页；post_logout 回跳参数指向登录页。
    assert "session/end" in response.headers["location"]
    assert client.signed_out_url.endswith("/api/v1/auth/sign-in")


@pytest.mark.asyncio
async def test_switch_account_falls_back_to_sign_in_on_error(monkeypatch):
    """Logto signOut 异常时仍应回跳登录页，保证切换链路不断。"""
    from fastapi import HTTPException

    class _BrokenClient:
        async def signOut(self, url):
            raise RuntimeError("logto unreachable")

    monkeypatch.setattr(auth_module, "_client", lambda _sid: _BrokenClient())
    monkeypatch.setattr(auth_module, "LOGTO_BASE_URL", "https://auth.example.com")

    class _State:
        principal = None

    class _Request:
        cookies = {}
        state = _State()

    response = await auth_module.switch_account(_Request())
    assert response.status_code == 302
    assert response.headers["location"] == "https://auth.example.com/api/v1/auth/sign-in"
