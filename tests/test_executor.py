"""Tests for DHCPProvisioner pipeline (services/executor.py).

run_powershell is mocked – no Windows / PowerShell required.
Run with:  pytest tests/test_executor.py
"""

import pytest
from ipaddress import IPv4Address
from unittest.mock import AsyncMock, patch

from models.schemas import DHCPScopeRequest
from services.executor import CommandResult, DHCPProvisioner


# --------------------------------------------------------------------------- #
#  Helpers
# --------------------------------------------------------------------------- #

def _ok(stdout: str = "") -> CommandResult:
    return CommandResult(return_code=0, stdout=stdout, stderr="")


def _fail(stderr: str = "PowerShell error") -> CommandResult:
    return CommandResult(return_code=1, stdout="", stderr=stderr)


MINIMAL_REQ = DHCPScopeRequest(
    scope_name="TEST-VLAN",
    network="10.0.1.0",
    subnet_mask="255.255.255.0",
    start_range="10.0.1.50",
    end_range="10.0.1.240",
    gateway="10.0.1.1",
)


# --------------------------------------------------------------------------- #
#  Happy path
# --------------------------------------------------------------------------- #

@pytest.mark.asyncio
async def test_full_provision_all_steps_succeed():
    with patch("services.executor.run_powershell", new_callable=AsyncMock) as mock_ps:
        mock_ps.return_value = _ok()
        provisioner = DHCPProvisioner(req=MINIMAL_REQ)
        steps = await provisioner.provision()

    assert all(s.success for s in steps)
    # create_scope + set_dns + set_gateway + 2 default exclusions = 5 calls minimum
    assert mock_ps.call_count >= 5


@pytest.mark.asyncio
async def test_steps_contain_expected_names():
    with patch("services.executor.run_powershell", new_callable=AsyncMock) as mock_ps:
        mock_ps.return_value = _ok()
        provisioner = DHCPProvisioner(req=MINIMAL_REQ)
        steps = await provisioner.provision()

    step_names = [s.step for s in steps]
    assert "create_scope" in step_names
    assert "set_dns_options" in step_names
    assert "set_gateway" in step_names


# --------------------------------------------------------------------------- #
#  Failure propagation
# --------------------------------------------------------------------------- #

@pytest.mark.asyncio
async def test_create_scope_failure_skips_remaining_steps():
    """A critical failure on step 1 must skip all subsequent steps."""
    with patch("services.executor.run_powershell", new_callable=AsyncMock) as mock_ps:
        mock_ps.return_value = _fail("Scope already exists")
        provisioner = DHCPProvisioner(req=MINIMAL_REQ)
        steps = await provisioner.provision()

    failed = [s for s in steps if not s.success]
    skipped = [s for s in steps if s.command == "(skipped)"]

    assert failed[0].step == "create_scope"
    assert len(skipped) > 0, "Subsequent steps should be skipped"


@pytest.mark.asyncio
async def test_exclusion_failure_does_not_abort_pipeline():
    """Exclusion failures are non-critical – failover should still run."""
    call_count = 0

    async def side_effect(cmd, **kwargs):
        nonlocal call_count
        call_count += 1
        # Fail only on exclusion commands
        if "ExclusionRange" in cmd:
            return _fail("Exclusion conflict")
        return _ok()

    with patch("services.executor.run_powershell", side_effect=side_effect):
        provisioner = DHCPProvisioner(req=MINIMAL_REQ)
        steps = await provisioner.provision()

    exclusion_steps = [s for s in steps if s.step.startswith("add_exclusion")]
    other_steps = [s for s in steps if not s.step.startswith("add_exclusion")]

    assert all(not s.success for s in exclusion_steps)
    # Non-exclusion steps should not be skipped
    assert all(s.command != "(skipped)" for s in other_steps)


# --------------------------------------------------------------------------- #
#  Command content
# --------------------------------------------------------------------------- #

@pytest.mark.asyncio
async def test_create_scope_command_contains_scope_name():
    captured = []

    async def capture(cmd, **kwargs):
        captured.append(cmd)
        return _ok()

    with patch("services.executor.run_powershell", side_effect=capture):
        provisioner = DHCPProvisioner(req=MINIMAL_REQ)
        await provisioner.provision()

    create_cmd = next(c for c in captured if "Add-DhcpServerv4Scope" in c)
    assert "TEST-VLAN" in create_cmd
    assert "10.0.1.50" in create_cmd
    assert "10.0.1.240" in create_cmd
