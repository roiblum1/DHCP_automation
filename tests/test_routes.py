"""HTTP-level tests for the FastAPI routes.

Uses FastAPI's TestClient + mock – no Windows / PowerShell required.
Run with:  pytest tests/test_routes.py
"""

import pytest
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

from main import app
from services.executor import CommandResult  # noqa: F401 – used in TestScopeExists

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


# --------------------------------------------------------------------------- #
#  GET /scopes/{scope_id}/exists
# --------------------------------------------------------------------------- #

class TestScopeExists:
    def test_scope_found_returns_true(self):
        with patch("services.executor.run_powershell", new_callable=AsyncMock) as mock_ps:
            mock_ps.return_value = _ok("ScopeId : 10.99.0.0")
            resp = client.get("/scopes/10.99.0.0/exists")
        assert resp.status_code == 200
        assert resp.json() == {"scope_id": "10.99.0.0", "exists": True}

    def test_scope_not_found_returns_false(self):
        with patch("services.executor.run_powershell", new_callable=AsyncMock) as mock_ps:
            mock_ps.return_value = _fail("Scope 10.99.0.0 is not present")
            resp = client.get("/scopes/10.99.0.0/exists")
        assert resp.status_code == 200
        assert resp.json() == {"scope_id": "10.99.0.0", "exists": False}

    def test_powershell_unavailable_returns_503(self):
        unavailable = CommandResult(return_code=-2, stdout="", stderr="powershell.exe not found")
        with patch("services.executor.run_powershell", new_callable=AsyncMock) as mock_ps:
            mock_ps.return_value = unavailable
            resp = client.get("/scopes/10.99.0.0/exists")
        assert resp.status_code == 503


# --------------------------------------------------------------------------- #
#  PATCH /scopes/{scope_id}/dns
# --------------------------------------------------------------------------- #

class TestUpdateDNS:
    def test_dns_update_success(self):
        with patch("services.executor.run_powershell", new_callable=AsyncMock) as mock_ps:
            mock_ps.return_value = _ok()
            resp = client.patch(
                "/scopes/10.99.0.0/dns",
                json={"dns_servers": ["10.10.1.5", "10.10.1.6"], "dns_domain": "lab.local"},
            )
        assert resp.status_code == 200
        body = resp.json()
        assert body["success"] is True
        assert body["scope_id"] == "10.99.0.0"
        assert "10.10.1.5" in body["dns_servers"]
        assert body["dns_domain"] == "lab.local"

    def test_dns_update_without_domain(self):
        with patch("services.executor.run_powershell", new_callable=AsyncMock) as mock_ps:
            mock_ps.return_value = _ok()
            resp = client.patch(
                "/scopes/10.99.0.0/dns",
                json={"dns_servers": ["8.8.8.8"]},
            )
        assert resp.status_code == 200
        assert resp.json()["dns_domain"] is None

    def test_dns_update_failure_returns_error(self):
        with patch("services.executor.run_powershell", new_callable=AsyncMock) as mock_ps:
            mock_ps.return_value = _fail("Scope not found")
            resp = client.patch(
                "/scopes/10.99.0.0/dns",
                json={"dns_servers": ["10.10.1.5"]},
            )
        assert resp.status_code == 200
        body = resp.json()
        assert body["success"] is False
        assert body["error"] == "Scope not found"

    def test_empty_dns_list_rejected(self):
        resp = client.patch("/scopes/10.99.0.0/dns", json={"dns_servers": []})
        assert resp.status_code == 422

    def test_command_contains_scope_id_and_dns(self):
        captured = []

        async def capture(cmd, **kwargs):
            captured.append(cmd)
            return _ok()

        with patch("services.executor.run_powershell", side_effect=capture):
            client.patch(
                "/scopes/10.99.0.0/dns",
                json={"dns_servers": ["10.10.1.5", "10.10.1.6"], "dns_domain": "corp.local"},
            )

        assert len(captured) == 1
        assert "10.99.0.0" in captured[0]
        assert "10.10.1.5,10.10.1.6" in captured[0]
        assert "corp.local" in captured[0]
