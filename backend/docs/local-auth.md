# Local Authentication Guide

This document describes how JWT authentication works in the Capstone backend during **local development**, how to configure it, how to generate tokens, and how to troubleshoot common issues.

For production auth (Keycloak / JWKS), see [production-auth.md](./production-auth.md) (full guide) or [README.md](../README.md#authorization-plug-and-play).

---

## Overview

This backend is a **token verifier**, not a **token issuer**.

| Responsibility | Handled by |
|----------------|------------|
| User login / signup | External system (local: you; production: Keycloak, Auth0, etc.) |
| Minting JWTs | External system (local: script; production: IdP) |
| Verifying JWT signature | This backend (`src/configs/_auth.py`) |
| Checking permissions | Middleware (`src/middlewares/_authz.py`) |

There is **no** built-in login endpoint or `/auth/token` route in this template. That is intentional: the same middleware works for local dev and production.

---

## Local vs Production Auth

| | **Local auth** | **Production auth** |
|---|----------------|---------------------|
| **Who issues the token?** | Developer (script / tool) | Identity provider (Keycloak, Auth0, Cognito) |
| **Backend role** | Verify with shared secret | Verify with IdP public keys (JWKS) |
| **Algorithm** | `HS256` | Usually `RS256` |
| **Config file** | `.env` on your machine | Production env / secrets manager |
| **Token source** | `jwt.encode` script | IdP login flow |

The middleware and controllers **do not change** when switching modes — only `.env` and where the token comes from.

---

## Request Flow

Every protected request passes through middleware before reaching controllers (e.g. document upload):

```
Client (Swagger / Frontend)
        │
        ▼
AuthenticationMiddleware     ← "Who are you?" (valid JWT?)
        │
        ▼
AuthorizationMiddleware      ← "Are you allowed?" (permissions in JWT)
        │
        ▼
Controller (e.g. upload_file)
```

### Public paths (no token required)

Defined in `src/middlewares/_public_paths.py`:

- `/api/health`
- `/docs`, `/redoc`, `/openapi.json`

All `/api/v1/*` routes require a valid Bearer token.

### Common error responses

| HTTP | Message | Meaning |
|------|---------|---------|
| 401 | `Authentication required` | No `Authorization: Bearer` header sent |
| 401 | `Invalid or expired token` | Token sent but signature, expiry, or format failed |
| 403 | `Insufficient permissions: ...` | Token valid but missing required permission |

---

## Local `.env` Configuration

Use these values in `.env` for local development:

```env
JWT_PROVIDER=shared_secret
JWT_ALGORITHMS=HS256
JWT_SECRET=dev-secret-change-me

# Leave empty in local mode
JWT_JWKS_URL=
JWT_ISSUER=
JWT_AUDIENCE=
JWT_PUBLIC_KEY=

JWT_REQUIRE_EXP=true
JWT_VERIFY_NBF=true
JWT_VERIFY_IAT=false
```

### Important notes

- Use `shared_secret` with an **underscore**, not `shared-secret`.
- `JWT_ALGORITHMS` must be `HS256` when using shared secret mode.
- The secret in your token-minting script must **exactly match** `JWT_SECRET`.
- For production, use a secret of at least 32 characters. Shorter secrets work locally but PyJWT may show a warning.

### What happens with wrong config

| Misconfiguration | Result |
|------------------|--------|
| `JWT_ALGORITHMS=RS256` + HS256 token | 401 Invalid or expired token |
| Token signed with different secret | 401 Invalid or expired token |
| `JWT_PROVIDER=auto` with empty JWKS/secret | Unpredictable fallback behavior |
| Server started before `.env` was fixed | Stale JWT config cached until full restart |

**Always fully restart the server after changing `.env`.** Uvicorn `--reload` watches Python files only, not `.env`.

---

## Permissions

Required permission is inferred from URL + HTTP method (see README).

| Route example | Required permission |
|---------------|---------------------|
| `POST /api/v1/documents/upload` | `documents:create.one` |
| `GET /api/v1/documents/` | `documents:read.all` |
| `GET /api/v1/documents/{id}` | `documents:read.one` |

### Permission format in JWT payload

- Canonical: `<resource>:<action>.<scope>` (e.g. `documents:create.one`)
- Wildcard for local dev: `*:*.*` (full access)

Example payload:

```json
{
  "sub": "dev@test.com",
  "email": "dev@test.com",
  "exp": 1735689600,
  "permissions": ["*:*.*"]
}
```

Or scoped for upload only:

```json
{
  "permissions": ["documents:create.one", "documents:read.all"]
}
```

---

## Token Validity

JWTs are **stateless**. The server does not store active sessions.

| Event | Token still valid? |
|-------|-------------------|
| Restart backend | **Yes** (if not expired and same `JWT_SECRET`) |
| Change `JWT_SECRET` | **No** — must mint new token |
| Past `exp` timestamp | **No** |
| Logout in Swagger | **Only in browser** — token string itself remains valid |

With `JWT_REQUIRE_EXP=true`, every token must include an `exp` claim (Unix timestamp in seconds).

Default dev one-liner uses **24 hours**:

```python
exp = int((datetime.now(timezone.utc) + timedelta(hours=24)).timestamp())
```

Adjust `timedelta(hours=24)` to any duration needed for dev.

### Check when a token expires

```powershell
uv run python -c "import jwt; print(jwt.decode('YOUR_TOKEN', options={'verify_signature': False}))"
```

Look at the `exp` field in the output.

---

## Methods to Generate a Token Locally

All methods produce the same result: a JWT string you paste into Swagger **Authorize** (raw token only — Swagger adds `Bearer` automatically).

### Method 1 — Terminal one-liner (quick)

```powershell
cd "c:\my projects\capstone\backend"
uv run python -c "import jwt; from datetime import datetime, timedelta, timezone; exp=int((datetime.now(timezone.utc)+timedelta(hours=24)).timestamp()); print(jwt.encode({'sub':'dev@test.com','email':'dev@test.com','exp':exp,'permissions':['*:*.*']}, 'YOUR_JWT_SECRET', algorithm='HS256'))"
```

Replace `YOUR_JWT_SECRET` with the value from `.env`.

| Pros | Cons |
|------|------|
| Fast, no new files | Long command, easy to typo |
| Same library as tests | Secret may appear in shell history |

---

### Method 2 — Dedicated Python script (recommended for team)

Create a script (e.g. `scripts/mint_dev_token.py`) that:

1. Loads `JWT_SECRET` from `.env` via `python-dotenv`
2. Builds payload with `sub`, `email`, `exp`, `permissions`
3. Prints `jwt.encode(..., algorithm="HS256")`

| Pros | Cons |
|------|------|
| Easy to review and share | Requires maintaining one file |
| Reads secret from `.env` automatically | Dev-only |

---

### Method 3 — Interactive Python (REPL)

```powershell
uv run python
```

Paste `jwt.encode` code manually. Good for learning JWT structure.

---

### Method 4 — Test fixtures (pytest only)

Already in `tests/conftest.py`:

- `auth_token_admin` — `permissions: ["*:*.*"]`, secret `test-secret`
- `auth_token_user` — read-only permissions

Uses `.env.test`, not necessarily your dev `.env`. Intended for automated tests, not Swagger.

---

### Method 5 — jwt.io (online)

Website: https://jwt.io

1. Set algorithm to **HS256**
2. Paste payload JSON and `JWT_SECRET`
3. Copy signed token

| Pros | Cons |
|------|------|
| Visual, no Python needed | Typing secret into a website is a security risk |
| Good for explaining JWT structure | Easy to misconfigure algorithm or `exp` |

Use only with dev secrets in trusted environments.

---

### Method 6 — Postman / Bruno / Insomnia

Use a pre-request script to sign a JWT and set:

```http
Authorization: Bearer {{token}}
```

Good for API collections and integration testing outside Swagger.

---

### Method 7 — VS Code REST Client

Store token in a variable in a `.http` file. Usually still mint token via Method 1 or 2 first.

---

### Method 8 — Dev-only API endpoint (not in template)

Some teams add `POST /dev/token` gated by `APP_ENV=development`. **Not implemented in this project** — would require custom code and careful security review.

---

### Method 9 — Production IdP (not local)

Keycloak / Auth0 / Cognito issues tokens after login. Configure `JWT_PROVIDER=jwks` — see README. Use when frontend has real login; not required for initial Swagger testing.

---

## Using the Token in Swagger

1. Open http://127.0.0.1:8000/docs
2. Click **Authorize** (top right)
3. Paste **only** the raw JWT (no `Bearer ` prefix)
4. Click **Authorize** → **Close**
5. Call protected endpoints (e.g. `POST /api/v1/documents/upload`)

Swagger showing **Authorized** only means a value was saved in the browser — it does not validate the token until a request is sent.

After changing `.env` or minting a new token: click **Logout**, then re-authorize.

---

## Running the Backend

### Start

```powershell
cd "c:\my projects\capstone\backend"
uv run uvicorn src.app:app --host 0.0.0.0 --port 8000 --reload
```

Or:

```powershell
uv run python main.py
```

### Stop

- **Preferred:** `Ctrl + C` in the terminal running the server
- **If port stuck:** kill Python processes:

```powershell
Get-Process python* -ErrorAction SilentlyContinue | Stop-Process -Force
```

Or capstone venv only:

```powershell
Get-Process python* -ErrorAction SilentlyContinue | Where-Object { $_.Path -like "*capstone\backend*" } | Stop-Process -Force
```

Verify port is free:

```powershell
netstat -ano | findstr ":8000"
```

Note: `netstat` may show stale PIDs after uvicorn `--reload`. If `taskkill` says "process not found", kill Python processes instead of trusting stale PIDs.

---

## Troubleshooting

### 401 — Authentication required

- No token sent
- Fix: Authorize in Swagger with a valid JWT

### 401 — Invalid or expired token

- Token sent but verification failed
- Checklist:
  - [ ] `JWT_SECRET` in `.env` matches secret used when minting
  - [ ] `JWT_PROVIDER=shared_secret` and `JWT_ALGORITHMS=HS256`
  - [ ] Token not expired (`exp` in future)
  - [ ] Server fully restarted after `.env` changes
  - [ ] Full token copied (no truncation, no extra spaces)

### 403 — Insufficient permissions

- Token valid but missing permission (e.g. upload needs `documents:create.one`)
- Fix: Add permission to payload or use `*:*.*` for local dev

### Server uses old JWT config

JWT verifier is cached at startup (`src/configs/_auth.py`). After any `.env` change:

1. Stop server completely (`Ctrl + C` or kill Python)
2. Start again
3. Mint fresh token and re-authorize in Swagger

---

## Security Notes

1. **Never commit `.env`** — it contains `JWT_SECRET` and API keys.
2. **Local tokens are dev credentials** — do not use shared-secret mode in production.
3. **Production:** use `JWT_PROVIDER=jwks` with Keycloak or similar; set `JWT_ISSUER` and `JWT_AUDIENCE`.
4. **JWTs cannot be revoked** without changing the secret or waiting for expiry — use short-lived tokens in production.
5. **Do not add a public token-minting endpoint** without strict environment gating.

---

## Code References

| File | Purpose |
|------|---------|
| `README.md` | Authorization overview, permission format, Keycloak example |
| `.env.example` | JWT environment variable template |
| `src/middlewares/_authn.py` | Validates Bearer token |
| `src/middlewares/_authz.py` | Checks permissions from JWT claims |
| `src/middlewares/_public_paths.py` | Routes that skip auth |
| `src/configs/_auth.py` | JWT verification (`shared_secret` / JWKS) |
| `src/app.py` | Swagger Bearer auth setup |
| `tests/conftest.py` | Example token minting for pytest |

---

## Recommended Workflow for This Project

| Stage | Approach |
|-------|----------|
| Learning / Swagger testing | Local `shared_secret` + Method 1 or 2 |
| Automated tests | `conftest.py` fixtures + `.env.test` |
| Frontend with login | Production IdP (`jwks`) |
| PM / demo | Method 2 script or jwt.io (structure explanation only) |

---

## Quick Reference Card

```env
# Local .env
JWT_PROVIDER=shared_secret
JWT_ALGORITHMS=HS256
JWT_SECRET=dev-secret-change-me
```

```powershell
# Mint token (replace secret)
uv run python -c "import jwt; from datetime import datetime, timedelta, timezone; exp=int((datetime.now(timezone.utc)+timedelta(hours=24)).timestamp()); print(jwt.encode({'sub':'dev@test.com','email':'dev@test.com','exp':exp,'permissions':['*:*.*']}, 'dev-secret-change-me', algorithm='HS256'))"
```

```http
# Request header
Authorization: Bearer <paste-token-here>
```

Token valid for: **24 hours** (default one-liner) · Server restart: **does not invalidate** · Secret change: **invalidates all tokens**
