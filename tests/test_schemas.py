"""Integration tests for Pydantic model validation (models/schemas.py).

No Windows / PowerShell required.
Run with:  pytest tests/test_schemas.py
"""

import pytest
from ipaddress import IPv4Address
from pydantic import ValidationError

from models.schemas import DHCPScopeRequest, ExclusionRange, FailoverConfig


MINIMAL = dict(
    scope_name="VLAN-120-Engineering",
    network="10.20.120.0",
    subnet_mask="255.255.255.0",
    start_range="10.20.120.50",
    end_range="10.20.120.240",
    gateway="10.20.120.1",
)


class TestDHCPScopeRequest:
    def test_minimal_request_accepted(self):
        req = DHCPScopeRequest(**MINIMAL)
        assert req.scope_name == "VLAN-120-Engineering"

    def test_default_exclusions_applied_when_omitted(self):
        req = DHCPScopeRequest(**MINIMAL)
        # Two default exclusion ranges should be generated
        assert len(req.exclusions) == 2
        assert req.exclusions[0].start_address == IPv4Address("10.20.120.1")
        assert req.exclusions[0].end_address == IPv4Address("10.20.120.10")

    def test_explicit_exclusions_override_defaults(self):
        req = DHCPScopeRequest(
            **MINIMAL,
            exclusions=[{"start_address": "10.20.120.200", "end_address": "10.20.120.210"}],
        )
        assert len(req.exclusions) == 1
        assert req.exclusions[0].start_address == IPv4Address("10.20.120.200")

    def test_invalid_subnet_mask_raises(self):
        with pytest.raises(ValidationError, match="not a valid contiguous subnet mask"):
            DHCPScopeRequest(**{**MINIMAL, "subnet_mask": "255.0.255.0"})

    def test_reversed_range_raises(self):
        with pytest.raises(ValidationError, match="less than end_range"):
            DHCPScopeRequest(**{**MINIMAL, "start_range": "10.20.120.240", "end_range": "10.20.120.50"})

    def test_range_outside_network_raises(self):
        # end_range is outside the /24 but still > start_range, so the network
        # check fires (not the range-order check which would give a different message)
        with pytest.raises(ValidationError, match="outside"):
            DHCPScopeRequest(**{**MINIMAL, "end_range": "10.20.121.1"})

    def test_default_dns_applied(self):
        req = DHCPScopeRequest(**MINIMAL)
        assert len(req.dns_servers) >= 1

    def test_custom_dns_accepted(self):
        req = DHCPScopeRequest(**MINIMAL, dns_servers=["8.8.8.8", "8.8.4.4"])
        assert IPv4Address("8.8.8.8") in req.dns_servers


class TestFailoverConfig:
    def test_hotstandby_defaults(self):
        fo = FailoverConfig()
        assert fo.mode == "HotStandby"

    def test_loadbalance_standby_role_raises(self):
        with pytest.raises(ValidationError, match="only meaningful for HotStandby"):
            FailoverConfig(mode="LoadBalance", server_role="Standby")

    def test_scope_request_with_failover_defaults(self):
        req = DHCPScopeRequest(**MINIMAL, failover={})
        assert req.failover is not None
        assert req.failover.mode == "HotStandby"
