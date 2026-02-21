# DHCP Automation API

A FastAPI service that provisions and manages Windows DHCP scopes via PowerShell.
Runs directly on the Windows DHCP server and exposes a REST API for scope creation, DNS configuration, exclusion ranges, and failover setup.

---

## Prerequisites

| Requirement | Notes |
|---|---|
| Windows Server | With the **DHCP Server** role installed |
| Python 3.10+ | [python.org](https://www.python.org/downloads/) — add to PATH during install |
| Run as Administrator | Or member of the **DHCP Administrators** local group |

---

## Installation

```powershell
# 1. Clone / copy the project to the server
cd C:\dhcp-api

# 2. Create and activate a virtual environment
python -m venv .venv
.venv\Scripts\Activate.ps1

# 3. Install dependencies
pip install -r requirements.txt
```

> **PowerShell execution policy** – if `Activate.ps1` is blocked, run once:
> ```powershell
> Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
> ```

---

## Configuration

Edit [`src/core/config.py`](src/core/config.py) before first run:

```python
DEFAULT_DNS_SERVERS       = ["10.10.1.5", "10.10.1.6"]   # your DNS servers
DEFAULT_DNS_DOMAIN        = "lab.local"                    # your domain
DEFAULT_FAILOVER_PARTNER  = "dhcp02.lab.local"            # standby DHCP server
DEFAULT_LEASE_DURATION_DAYS = 8
```

---

## Running

```powershell
cd src

# HTTP (development / internal network)
uvicorn main:app --host 0.0.0.0 --port 8080

# HTTPS (recommended for production)
uvicorn main:app --host 0.0.0.0 --port 8443 --ssl-keyfile key.pem --ssl-certfile cert.pem
```

Interactive API docs are available at `http(s)://<server>:<port>/docs`.

---

## API Endpoints

| Method | Path | Description |
|---|---|---|
| `GET` | `/health` | Check DHCP service reachability |
| `POST` | `/scopes` | Create scope with DNS, exclusions, failover |
| `GET` | `/scopes` | List all scopes |
| `GET` | `/scopes/{scope_id}` | Get scope details |
| `GET` | `/scopes/{scope_id}/exists` | Check if a scope exists for a segment → `true`/`false` |
| `DELETE` | `/scopes/{scope_id}` | Remove a scope |
| `PATCH` | `/scopes/{scope_id}/dns` | Update DNS servers / domain suffix for a scope |
| `POST` | `/scopes/{scope_id}/exclusions` | Add exclusion range |
| `DELETE` | `/scopes/{scope_id}/exclusions` | Remove exclusion range |
| `GET` | `/failover` | List failover relationships |

### Minimal create request

```json
{
  "scope_name": "VLAN-120-Engineering",
  "network": "10.20.120.0",
  "subnet_mask": "255.255.255.0",
  "start_range": "10.20.120.50",
  "end_range": "10.20.120.240",
  "gateway": "10.20.120.1",
  "failover": {}
}
```

DNS, exclusions, and failover defaults are applied from `config.py` when omitted.
See [`example_requests.json`](example_requests.json) for full examples.

### Check if a scope exists

```
GET /scopes/10.20.120.0/exists
```

```json
{ "scope_id": "10.20.120.0", "exists": true }
```

Returns `exists: false` when the scope is not found. Returns `503` only if PowerShell itself is unavailable.

### Update DNS for an existing scope

```
PATCH /scopes/10.20.120.0/dns
```

```json
{
  "dns_servers": ["10.10.1.5", "10.10.1.6"],
  "dns_domain": "corp.local"
}
```

`dns_domain` is optional — omit it to leave the current suffix unchanged.

```json
{
  "scope_id": "10.20.120.0",
  "dns_servers": ["10.10.1.5", "10.10.1.6"],
  "dns_domain": "corp.local",
  "success": true,
  "error": null
}
```

### Response codes

| Code | Meaning |
|---|---|
| `200` | Request processed (check `success` field in body for DNS/exists results) |
| `201` | Scope created, all steps succeeded |
| `207` | Scope partially created (at least one step failed) |
| `422` | Invalid request payload |
| `503` | DHCP service unreachable |

---

## Project Structure

```
src/
├── main.py               # App entry point
├── core/
│   ├── config.py         # Defaults (DNS, failover, exclusions, lease)
│   └── decorators.py     # @log_route, @http_response
├── models/
│   ├── schemas.py        # Pydantic request/response models
│   └── validators.py     # Pure validation logic (no framework dependency)
├── services/
│   └── executor.py       # PowerShell runner + DHCPProvisioner pipeline
└── api/
    ├── router.py
    └── routes/
        ├── health.py
        ├── scopes.py
        ├── exclusions.py
        ├── failover.py
        └── dns.py
tests/
    ├── test_validators.py  # Pure unit tests (no Windows needed)
    ├── test_schemas.py     # Pydantic validation tests (no Windows needed)
    ├── test_executor.py    # Pipeline tests with mocked PowerShell
    └── test_routes.py      # HTTP-layer tests with mocked PowerShell
```

---

## Testing

Tests run on **any OS** — PowerShell is mocked.

```bash
# Activate venv first, then:
pytest

# Verbose output
pytest -v

# Single file
pytest tests/test_validators.py
```

---

## Logging

Every request is logged with entry, outcome, and elapsed time:

```
2025-01-15 10:23:41 [INFO]  dhcp_api.routes.create_scope: → create_scope
2025-01-15 10:23:41 [INFO]  dhcp_api.executor: Executing: Add-DhcpServerv4Scope ...
2025-01-15 10:23:42 [INFO]  dhcp_api.routes.create_scope: ← create_scope OK (812 ms)
```
