"""DNS configuration endpoints for existing DHCP scopes."""

from fastapi import APIRouter

from core.decorators import http_response, log_route
from models.schemas import DNSUpdateRequest, DNSUpdateResponse
from services import executor

router = APIRouter(prefix="/scopes", tags=["dns"])


@router.patch(
    "/{scope_id}/dns",
    response_model=DNSUpdateResponse,
    summary="Update DNS servers (and optional domain suffix) for an existing scope",
)
@log_route
@http_response
async def update_dns(scope_id: str, req: DNSUpdateRequest):
    """
    Overwrites the DNS server list and (optionally) the DNS domain suffix
    for the given scope using `Set-DhcpServerv4OptionValue`.

    - **dns_servers** – replaces the current list (option 006)
    - **dns_domain** – sets the DNS suffix (option 015); omit to leave unchanged
    """
    dns_csv = ",".join(str(ip) for ip in req.dns_servers)
    cmd = f"Set-DhcpServerv4OptionValue -ScopeId {scope_id} -DnsServer {dns_csv}"
    if req.dns_domain:
        cmd += f' -DnsDomain "{req.dns_domain}"'

    result = await executor.run_powershell(cmd)

    return DNSUpdateResponse(
        scope_id=scope_id,
        dns_servers=[str(ip) for ip in req.dns_servers],
        dns_domain=req.dns_domain,
        success=result.success,
        error=result.stderr if not result.success else None,
    )
