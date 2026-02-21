"""HTTP-level tests for the FastAPI routes.

Uses FastAPI's TestClient + mock – no Windows / PowerShell required.
Run with:  pytest tests/test_routes.py
"""

import pytest
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

from main import app
from services.executor import CommandResult

client = TestClient(app)


def _ok(stdout: str = "") -> CommandResult:
    return CommandResult(return_code=0, stdout=stdout, stderr="")


def _fail(stderr: str = "PowerShell error") -> CommandResult:
    return CommandResult(return_code=1, stdout="", stderr=stderr)


SCOPE_PAYLOAD = {
    "scope_name": "VLAN-99-Test",
    "network": "10.99.0.0",
    "subnet_mask": "255.255.255.0",
    "start_range": "10.99.0.50",
    "end_range": "10.99.0.240",
    "gateway": "10.99.0.1",
    "failover": None,
}


# --------------------------------------------------------------------------- #
#  GET /health
# --------------------------------------------------------------------------- #

class TestHealth:
    def test_healthy_returns_200(self):
        with patch("services.executor.run_powershell", new_callable=AsyncMock) as mock_ps:
            mock_ps.return_value = _ok("IsDomainJoined: True")
            resp = client.get("/health")
        assert resp.status_code == 200
        assert resp.json()["status"] == "healthy"

    def test_unhealthy_returns_503(self):
        with patch("services.executor.run_powershell", new_callable=AsyncMock) as mock_ps:
            mock_ps.return_value = _fail("DHCP service not running")
            resp = client.get("/health")
        assert resp.status_code == 503
        assert resp.json()["status"] == "unhealthy"


# --------------------------------------------------------------------------- #
#  POST /scopes
# --------------------------------------------------------------------------- #

class TestCreateScope:
    def test_full_success_returns_201(self):
        with patch("services.executor.run_powershell", new_callable=AsyncMock) as mock_ps:
            mock_ps.return_value = _ok()
            resp = client.post("/scopes", json=SCOPE_PAYLOAD)
        assert resp.status_code == 201
        body = resp.json()
        assert body["overall_success"] is True
        assert body["scope_name"] == "VLAN-99-Test"

    def test_partial_failure_returns_207(self):
        call_count = 0

        async def side_effect(cmd, **kwargs):
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                return _fail("Scope creation failed")
            return _ok()

        with patch("services.executor.run_powershell", side_effect=side_effect):
            resp = client.post("/scopes", json=SCOPE_PAYLOAD)
        assert resp.status_code == 207
        assert resp.json()["overall_success"] is False

    def test_invalid_payload_returns_422(self):
        resp = client.post("/scopes", json={"scope_name": "bad"})
        assert resp.status_code == 422

    def test_invalid_subnet_mask_returns_422(self):
        payload = {**SCOPE_PAYLOAD, "subnet_mask": "255.0.255.0"}
        resp = client.post("/scopes", json=payload)
        assert resp.status_code == 422


# --------------------------------------------------------------------------- #
#  GET /scopes
# --------------------------------------------------------------------------- #

class TestListScopes:
    def test_success_returns_200(self):
        with patch("services.executor.run_powershell", new_callable=AsyncMock) as mock_ps:
            mock_ps.return_value = _ok('[{"ScopeId":"10.99.0.0"}]')
            resp = client.get("/scopes")
        assert resp.status_code == 200

    def test_powershell_failure_returns_500(self):
        with patch("services.executor.run_powershell", new_callable=AsyncMock) as mock_ps:
            mock_ps.return_value = _fail()
            resp = client.get("/scopes")
        assert resp.status_code == 500


# --------------------------------------------------------------------------- #
#  DELETE /scopes/{scope_id}
# --------------------------------------------------------------------------- #

class TestDeleteScope:
    def test_success_returns_200(self):
        with patch("services.executor.run_powershell", new_callable=AsyncMock) as mock_ps:
            mock_ps.return_value = _ok()
            resp = client.delete("/scopes/10.99.0.0")
        assert resp.status_code == 200
        assert resp.json()["deleted"] == "10.99.0.0"
