import asyncio
import httpx
import pytest
from fastapi.testclient import TestClient
from app.config import settings
from app.main import app
from app.ocs_client import (
    OCSUpstreamError,
    calculate_aggregates,
    fetch_dashboard_summary,
    normalize_user_quota,
)

client = TestClient(app)


def test_normalize_finite_quota():
    dto = normalize_user_quota("user01", {"quota": {"used": 1073741824, "quota": 2147483648}})
    assert dto.is_unlimited is False
    assert dto.quota_bytes == 2147483648
    assert dto.free_bytes == 1073741824
    assert dto.usage_percentage == 50.0
    assert dto.is_over_quota is False


def test_normalize_unlimited_and_zero_markers():
    for marker in (-3, "-3", "none", None, 0):
        dto = normalize_user_quota("user_unlim", {"quota": {"used": 500, "quota": marker}})
        assert dto.is_unlimited is True
        assert dto.quota_bytes is None
        assert dto.free_bytes is None
        assert dto.usage_percentage == 0.0


def test_normalize_over_quota_clamps_free_bytes():
    dto = normalize_user_quota("user_over", {"quota": {"used": 3000, "quota": 2000}})
    assert dto.free_bytes == 0
    assert dto.used_bytes == 3000
    assert dto.usage_percentage == 150.0
    assert dto.is_over_quota is True


def test_aggregate_excludes_unlimited_from_denominator():
    u1 = normalize_user_quota("u1", {"quota": {"used": 500, "quota": 1000}})
    u2 = normalize_user_quota("u2", {"quota": {"used": 5000, "quota": -3}})
    summary = calculate_aggregates([u1, u2])

    assert summary.total_users == 2
    assert summary.total_allocated_bytes == 1000
    assert summary.total_used_bytes == 5500
    assert summary.overall_usage_percentage == 50.0


def test_auth_flow_and_protected_endpoint():
    unauth = client.get("/api/dashboard/summary")
    assert unauth.status_code == 401

    bad_login = client.post("/api/auth/login", json={"username": "admin", "password": "wrong"})
    assert bad_login.status_code == 401

    good_login = client.post(
        "/api/auth/login",
        json={
            "username": settings.dashboard_admin_user,
            "password": settings.dashboard_admin_password,
        },
    )
    assert good_login.status_code == 200
    assert "HttpOnly" in good_login.headers.get("set-cookie", "")

    logout = client.post("/api/auth/logout", headers={"X-Requested-With": "XMLHttpRequest"})
    assert logout.status_code == 200

    after_logout = client.get("/api/dashboard/summary")
    assert after_logout.status_code == 401


def test_ocs_concurrent_fetch_partial_failure_and_read_only():
    seen_methods: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_methods.append(request.method)
        assert request.headers.get("OCS-APIRequest") == "true"

        if request.url.path == "/ocs/v2.php/cloud/users":
            return httpx.Response(200, json={"ocs": {"data": {"users": ["u1", "u2", "u3"]}}})
        if request.url.path == "/ocs/v2.php/cloud/users/u1":
            return httpx.Response(200, json={"ocs": {"data": {"quota": {"used": 250, "quota": 1000}}}})
        if request.url.path == "/ocs/v2.php/cloud/users/u2":
            return httpx.Response(200, json={"ocs": {"data": {"quota": {"used": 500, "quota": -3}}}})
        return httpx.Response(500, json={"error": "upstream error"})

    async def run():
        transport = httpx.MockTransport(handler)
        async with httpx.AsyncClient(
            base_url="http://privora-nextcloud",
            headers={"OCS-APIRequest": "true"},
            transport=transport,
        ) as mock_client:
            return await fetch_dashboard_summary(client=mock_client)

    result = asyncio.run(run())

    assert result.partial_failure is True
    assert result.warning_message is not None
    assert len(result.users) == 2
    assert {u.user_id for u in result.users} == {"u1", "u2"}
    assert all(method == "GET" for method in seen_methods)


def test_ocs_upstream_error_cases():
    def run_with_handler(handler):
        async def _inner():
            transport = httpx.MockTransport(handler)
            async with httpx.AsyncClient(
                base_url="http://privora-nextcloud",
                headers={"OCS-APIRequest": "true"},
                transport=transport,
            ) as mock_client:
                return await fetch_dashboard_summary(client=mock_client)

        return asyncio.run(_inner())

    with pytest.raises(OCSUpstreamError) as exc_auth:
        run_with_handler(lambda req: httpx.Response(401))
    assert exc_auth.value.status_code == 502

    with pytest.raises(OCSUpstreamError) as exc_404:
        run_with_handler(lambda req: httpx.Response(404))
    assert exc_404.value.status_code == 502

    with pytest.raises(OCSUpstreamError) as exc_bad_json:
        run_with_handler(lambda req: httpx.Response(200, json={"unexpected": "structure"}))
    assert exc_bad_json.value.status_code == 502

    def timeout_handler(request: httpx.Request):
        raise httpx.ReadTimeout("timeout", request=request)

    with pytest.raises(OCSUpstreamError) as exc_timeout:
        run_with_handler(timeout_handler)
    assert exc_timeout.value.status_code == 504


def test_no_secrets_leaked_in_frontend_or_errors(caplog):
    html = client.get("/").text
    js = client.get("/static/app.js").text
    assert settings.session_secret_key not in html
    assert settings.session_secret_key not in js
    assert settings.session_secret_key not in caplog.text

    if settings.nextcloud_api_app_password:
        assert settings.nextcloud_api_app_password not in html
        assert settings.nextcloud_api_app_password not in js
        assert settings.nextcloud_api_app_password not in caplog.text