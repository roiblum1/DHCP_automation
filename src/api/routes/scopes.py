"""DHCP scope CRUD endpoints."""

from fastapi import APIRouter, HTTPException, status
from fastapi.responses import JSONResponse

from core.decorators import http_response, log_route
from models.schemas import DHCPScopeRequest, DHCPScopeResponse, ScopeExistsResponse
from services import executor
from services.executor import DHCPProvisioner

router = APIRouter(prefix="/scopes", tags=["scopes"])


@router.post(
    "",
    response_model=DHCPScopeResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a DHCP scope with DNS, exclusions, and optional failover",
)
@log_route
@http_response
async def create_scope(req: DHCPScopeRequest):
    """
    Full scope provisioning pipeline:

    1. **Create scope** – `Add-DhcpServerv4Scope`
    2. **Set DNS options** – `Set-DhcpServerv4OptionValue` (option 006 + 015)
    3. **Set gateway** – router option 003 (if provided)
    4. **Add exclusions** – `Add-DhcpServerv4ExclusionRange`
    5. **Configure failover** – `Add-DhcpServerv4Failover` (if provided)

    If a critical step fails (scope creation, DNS), subsequent steps are skipped.
    Exclusion failures are non-critical and won't abort the pipeline.
    """
    provisioner = DHCPProvisioner(req=req)
    steps = await provisioner.provision()
    overall = all(s.success for s in steps)

    response = DHCPScopeResponse(
        scope_name=req.scope_name,
        network=str(req.network),
        overall_success=overall,
        steps=steps,
    )

    if not overall:
        return JSONResponse(
            status_code=status.HTTP_207_MULTI_STATUS,
            content=response.model_dump(),
        )
    return response


@router.get("", summary="List all DHCP scopes")
@log_route
@http_response
async def list_scopes():
    result = await executor.run_powershell(
        "Get-DhcpServerv4Scope | Select-Object ScopeId, Name, SubnetMask, StartRange, EndRange, State "
        "| ConvertTo-Json -Compress"
    )
    if not result.success:
        raise HTTPException(status_code=500, detail=result.stderr)
    return JSONResponse(content={"scopes_raw": result.stdout})


@router.get("/{scope_id}", summary="Get details for a single scope")
@log_route
@http_response
async def get_scope(scope_id: str):
    commands = {
        "scope": f"Get-DhcpServerv4Scope -ScopeId {scope_id} | ConvertTo-Json -Compress",
        "options": f"Get-DhcpServerv4OptionValue -ScopeId {scope_id} | ConvertTo-Json -Compress",
        "exclusions": f"Get-DhcpServerv4ExclusionRange -ScopeId {scope_id} | ConvertTo-Json -Compress",
    }
    data = {}
    for key, cmd in commands.items():
        r = await executor.run_powershell(cmd)
        data[key] = r.stdout if r.success else {"error": r.stderr}
    return data


@router.get(
    "/{scope_id}/exists",
    response_model=ScopeExistsResponse,
    summary="Check whether a scope exists for a given network segment",
)
@log_route
@http_response
async def scope_exists(scope_id: str):
    result = await executor.run_powershell(f"Get-DhcpServerv4Scope -ScopeId {scope_id}")
    # rc < 0 means powershell.exe is unavailable (not a "not found" answer)
    if result.return_code < 0:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=result.stderr)
    return ScopeExistsResponse(scope_id=scope_id, exists=result.success)


@router.delete("/{scope_id}", summary="Remove a DHCP scope")
@log_route
@http_response
async def delete_scope(scope_id: str):
    result = await executor.run_powershell(f"Remove-DhcpServerv4Scope -ScopeId {scope_id} -Force")
    if not result.success:
        raise HTTPException(status_code=500, detail=result.stderr)
    return {"deleted": scope_id}
