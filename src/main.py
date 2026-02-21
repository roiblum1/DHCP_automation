"""DHCP Management API – FastAPI application entry point.

Run from the src/ directory:
    uvicorn main:app --host 0.0.0.0 --port 8443 --ssl-keyfile key.pem --ssl-certfile cert.pem
"""

import logging

from fastapi import FastAPI

from api.router import router

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)

app = FastAPI(
    title="Windows DHCP Management API",
    version="1.1.0",
    description="Provision and manage DHCP scopes on a Windows DHCP server via PowerShell.",
)

app.include_router(router)
