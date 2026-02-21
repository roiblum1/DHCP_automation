"""Exclusion range management endpoints."""

from fastapi import APIRouter, HTTPException

from core.decorators import http_response, log_route
from services import executor

router = APIRouter(prefix="/scopes", tags=["exclusions"])


@router.post("/{scope_id}/exclusions")
@log_route
@http_response
async def add_exclusion(scope_id: str, start: str, end: str):
    result = await executor.run_powershell(
        f"Add-DhcpServerv4ExclusionRange -ScopeId {scope_id} -StartRange {start} -EndRange {end}"
    )
    if not result.success:
        raise HTTPException(status_code=500, detail=result.stderr)
    return {"scope_id": scope_id, "exclusion_added": {"start": start, "end": end}}


@router.delete("/{scope_id}/exclusions")
@log_route
@http_response
async def remove_exclusion(scope_id: str, start: str, end: str):
    result = await executor.run_powershell(
        f"Remove-DhcpServerv4ExclusionRange -ScopeId {scope_id} -StartRange {start} -EndRange {end}"
    )
    if not result.success:
        raise HTTPException(status_code=500, detail=result.stderr)
    return {"scope_id": scope_id, "exclusion_removed": {"start": start, "end": end}}
