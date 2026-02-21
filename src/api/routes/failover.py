"""Failover relationship endpoints."""

from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse

from core.decorators import http_response, log_route
from services import executor

router = APIRouter(prefix="/failover", tags=["failover"])


@router.get("", summary="List all failover relationships")
@log_route
@http_response
async def list_failover():
    result = await executor.run_powershell("Get-DhcpServerv4Failover | ConvertTo-Json -Compress")
    if not result.success:
        raise HTTPException(status_code=500, detail=result.stderr)
    return JSONResponse(content={"failover_raw": result.stdout})
