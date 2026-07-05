# Production Authentication Guide (Option B — External IdP)

This document explains **production-level authentication** for the Capstone RAG project: how it works, why it is designed this way, every major approach you can choose, common confusions, and step-by-step setup with Keycloak.

**Companion doc:** [local-auth.md](./local-auth.md) covers **Option A — local dev** (shared secret, manual JWT minting).

---

## Table of contents

1. [What is Option B?](#1-what-is-option-b)
2. [Core vocabulary — what to call things](#2-core-vocabulary--what-to-call-things)
3. [The three layers of auth](#3-the-three-layers-of-auth)
4. [What your backend does and does NOT do](#4-what-your-backend-does-and-does-not-do)
5. [Can auth live in the same FastAPI app?](#5-can-auth-live-in-the-same-fastapi-app)
6. [Do you always need a separate auth server?](#6-do-you-always-need-a-separate-auth-server)
7. [What runs where — processes and ports](#7-what-runs-where--processes-and-ports)
8. [Login page, signup, and paste-token confusion](#8-login-page-signup-and-paste-token-confusion)
9. [All paths to production auth](#9-all-paths-to-production-auth)
10. [How the backend verifies tokens (JWKS)](#10-how-the-backend-verifies-tokens-jwks)
11. [Permissions in the JWT](#11-permissions-in-the-jwt)
12. [Frontend role (Streamlit)](#12-frontend-role-streamlit)
13. [Configuration reference](#13-configuration-reference)
14. [Hands-on setup with Keycloak](#14-hands-on-setup-with-keycloak)
15. [Testing checklist](#15-testing-checklist)
16. [Switching between Option A and Option B](#16-switching-between-option-a-and-option-b)
17. [Troubleshooting FAQ](#17-troubleshooting-faq)
18. [How to explain this to a PM or teammate](#18-how-to-explain-this-to-a-pm-or-teammate)
19. [Code references in this repo](#19-code-references-in-this-repo)

---

## 1. What is Option B?

**Option B (production auth)** means:

- Users authenticate with an **Identity Provider (IdP)** — e.g. Keycloak, Auth0, Azure AD.
- The IdP **issues** signed JWT **access tokens**.
- Your **FastAPI RAG API** only **verifies** those tokens and checks **permissions** — it does not handle login or store passwords.

| | Option A (local dev) | Option B (production) |
|---|----------------------|------------------------|
| Who issues the token? | You (script / Dev tab) | IdP after login |
| Backend verify mode | `JWT_PROVIDER=shared_secret`, HS256 | `JWT_PROVIDER=jwks`, RS256 |
| Passwords | None | Managed by IdP |
| Extra service? | No | Yes (IdP — self-hosted or cloud) |
| Good for | Development, Swagger | Staging, production, demos with real login |

**Important:** Switching from A to B changes **`.env` and where tokens come from**. Your RAG code (upload, search, chunks) stays the same.

---

## 2. Core vocabulary — what to call things

Use this language in standups, with your PM, or when asking DevOps for help.

| Term | Meaning | Your capstone example |
|------|---------|------------------------|
| **IdP (Identity Provider)** | System that handles login and issues tokens | Keycloak on `:8080`, or Auth0 cloud |
| **Resource server** | API that protects resources and validates tokens | FastAPI backend on `:8000` |
| **Client** | App that gets a token and calls the API | Streamlit on `:8501` |
| **Access token (JWT)** | Proof of identity sent as `Authorization: Bearer ...` | Returned by IdP after login |
| **OIDC** | OpenID Connect — login + identity on top of OAuth 2.0 | What Keycloak/Auth0 implement |
| **JWKS** | JSON Web Key Set — public keys URL for verifying RS256 tokens | `.../protocol/openid-connect/certs` |
| **Claims** | Fields inside the JWT payload | `sub`, `email`, `permissions`, `exp` |
| **Realm** | Tenant / namespace inside Keycloak | `capstone` |
| **Client (OAuth)** | Registered app allowed to request tokens | `capstone-frontend` |

### The one sentence that is always correct

> **Our API is a resource server — it validates JWTs. Users authenticate with an Identity Provider (e.g. Keycloak), which issues the tokens; we do not issue tokens in the RAG API.**

### What NOT to say (ambiguous)

| Avoid | Say instead |
|-------|-------------|
| “We need a separate auth server” (vague) | “We need an **IdP**; our API **validates** tokens via **JWKS**” |
| “Auth is in the backend” | “**JWT authorization middleware** is in the backend; **login** is in the **IdP**” |
| “We built an auth service” (you didn’t) | “We integrated with **Keycloak / Auth0**” |

---

## 3. The three layers of auth

Every production setup has the same three layers:

```mermaid
flowchart TD
    subgraph L1 [Layer 1 — Identity]
        A[User logs in via IdP or client]
    end
    subgraph L2 [Layer 2 — Token]
        B[IdP issues access_token JWT]
    end
    subgraph L3 [Layer 3 — API]
        C[Backend verifies JWT + permissions]
    end
    A --> B --> C
```

| Layer | Question answered | Handled by |
|-------|-------------------|------------|
| **1. Identity** | Who is this user? | IdP (login, passwords, SSO) |
| **2. Token** | How do they prove it on each request? | JWT access token |
| **3. API authorization** | Are they allowed to upload/search? | Your middleware + `permissions` claim |

---

## 4. What your backend does and does NOT do

### Does

- Read `Authorization: Bearer <token>` on `/api/v1/*` routes.
- Verify JWT signature (JWKS in production).
- Check expiry (`exp`).
- Enforce permissions (e.g. upload needs `documents:create.one`).
- Attach user context from token claims (`sub`, `email`).

### Does NOT

- Provide `POST /login` or `POST /signup`.
- Store user passwords.
- Mint production JWTs.
- Know whether the user “signed up” in your app.

This is **by design** in the FastAPI template. See [README.md](../README.md#authorization-plug-and-play).

### Request flow (production)

```mermaid
sequenceDiagram
    participant User
    participant Frontend as Streamlit :8501
    participant IdP as Keycloak :8080
    participant API as FastAPI :8000

    User->>Frontend: Enter username/password
    Frontend->>IdP: POST /token (grant_type=password)
    IdP->>Frontend: access_token (JWT)
    Frontend->>API: POST /documents/upload + Bearer token
    API->>API: Fetch JWKS, verify signature, check permissions
    API->>Frontend: 200 OK
```

---

## 5. Can auth live in the same FastAPI app?

**Technically yes. Your template intentionally says no.**

### Option — Auth inside the same FastAPI app (NOT your template)

You would add to the **same** app on port 8000:

```
POST /login       → check password, return JWT
POST /signup      → create user in YOUR database
POST /documents/upload
GET  /documents/search/ask
...
```

You would need: users table, password hashing, token minting, password reset, etc.

**Analogy:** One building — security desk and RAG desk in the same room.

| Pros | Cons |
|------|------|
| One process to deploy | You own all security features |
| Simple for tiny solo projects | Not OIDC standard |
| | Harder for teams / MFA / SSO |

### Option B — Auth outside (YOUR template)

```
Keycloak :8080     → login, users, issue JWT
FastAPI  :8000     → RAG only, verify JWT
Streamlit :8501    → UI, get token from IdP, call API
```

**Analogy:** Security in another building; your API only checks the badge.

| Pros | Cons |
|------|------|
| IdP handles login, MFA, SSO | Need IdP setup |
| Industry standard (OIDC) | Extra service (or cloud IdP) |
| Backend stays focused on RAG | |

**Conclusion for capstone:** Use **external IdP (Option B)**. Do not build login into FastAPI unless explicitly required.

---

## 6. Do you always need a separate auth server?

**You always need an identity authority for production — but you do not always run it yourself.**

| Setup | Separate process? | Who runs the IdP? |
|-------|-------------------|-------------------|
| Local JWT (Option A) | No | N/A — you mint tokens |
| Keycloak in Docker (learning) | Yes — `:8080` on your laptop | **You** |
| Auth0 / Cognito / Azure AD | Logically separate | **Cloud provider** — you don’t run a server |
| Company SSO | Logically separate | **IT department** |

### What “separate auth server” really means

It is **NOT** “you must write a second FastAPI app called `auth-service`.”

It **IS**: **something other than your RAG API must issue and sign JWTs.**

That “something” is usually:

- Keycloak (Docker on your machine), or
- Auth0’s cloud URL (you never run `:8080` locally).

---

## 7. What runs where — processes and ports

### Local development with production auth (three processes, one laptop)

| Process | Port | Role |
|---------|------|------|
| **Streamlit** | 8501 | UI — login form, upload, search |
| **Keycloak** | 8080 | IdP — login, users, **issue** JWT |
| **FastAPI** | 8000 | RAG API — **verify** JWT |

```mermaid
flowchart LR
    subgraph laptop [Your laptop]
        F[Streamlit :8501]
        K[Keycloak :8080]
        B[FastAPI :8000]
    end
    F -->|credentials| K
    K -->|access_token| F
    F -->|Bearer token| B
```

Three programs ≠ three physical servers. Like running browser + database + API together.

### Production with managed IdP (two processes you run)

| Process | Port | Role |
|---------|------|------|
| **Streamlit / React** | 8501 / 443 | Client |
| **FastAPI** | 8000 / 443 | Resource server |
| **Auth0 / Azure** | Their cloud URL | IdP — **someone else’s server** |

You **stop running Keycloak on :8080**. Same architecture, different host for the IdP.

---

## 8. Login page, signup, and paste-token confusion

### Do you need a login page for Option B?

**Yes — users need a way to authenticate.** But:

- The login UI can be on **Streamlit** (username/password form → calls IdP).
- Or **Keycloak’s hosted page** (redirect — “Sign in” button only).
- Your **FastAPI backend does not need a login page.**

### Do you need signup in your app?

**Not for capstone testing.**

| Who creates users? | When |
|--------------------|------|
| **Keycloak admin** | Now — Users → Add user → Set password |
| **Self-registration in Keycloak** | Optional — enable in realm settings |
| **Signup page in Streamlit** | Not built — would call IdP registration API |

There is **no signup in your RAG app** today. For demo: admin creates `demo` / `demo` in Keycloak.

### Paste token vs login — why both exist?

| Method | What happens | When to use |
|--------|--------------|-------------|
| **Paste / generate token** | You create JWT manually | **Option A — dev only** |
| **Login with username/password** | IdP creates JWT after checking credentials | **Option B — production** |

**Same end result:** API receives `Authorization: Bearer <JWT>`.

**Different path to get the token:**

- Dev: you mint it (script or **Developer (local JWT)** tab).
- Production: IdP mints it after login (**Production (Keycloak)** tab).

Swagger “Authorize” paste is **dev-style**, not how real users work in production.

### Why production login is more than “generating tokens”

Login also means:

- IdP validates **real password** (you don’t know `JWT_SECRET`).
- Token is tied to a **real user** (`sub`, `email`).
- Token **expires** (e.g. 5–15 min) — must refresh or re-login.
- User can be **disabled** in IdP without changing your API.
- **Permissions** can differ per user via IdP roles/mappers.

---

## 9. All paths to production auth

### 9.1 Login flows (OAuth 2.0 / OIDC)

| Flow | How it works | Prefer when | Capstone |
|------|--------------|-------------|----------|
| **Authorization Code + PKCE** | Redirect to IdP → code → exchange for token | **Real production web apps** | Phase 3 if React |
| **IdP-hosted login (redirect)** | Your app only has “Sign in” button | Production, minimal UI | Alternative to password form |
| **Resource Owner Password (direct grant)** | Username/password in your app → IdP token endpoint | **Learning, Streamlit demo** | **Current Production tab** |
| **Social / SSO** | Sign in with Google/Microsoft | Enterprise / consumer | Optional |
| **Client credentials** | Machine uses client_id + secret | Cron, microservices | Not for human users |
| **API keys** | Static key in header | Simple public APIs | **Not** your JWT template |

**Recommendation for capstone journey:**

1. **Phase 1 (done):** Option A — local JWT.
2. **Phase 2 (next):** Keycloak + password grant + JWKS.
3. **Phase 3:** Same IdP + Authorization Code + PKCE (if frontend grows).

### 9.2 Identity Provider choices

| IdP | Type | Best for | You run server? |
|-----|------|----------|-----------------|
| **Keycloak** | Open source, self-hosted | Capstone, learning, control | Yes (Docker) |
| **Auth0** | SaaS | Fast MVP | No |
| **AWS Cognito** | AWS | App on AWS | No |
| **Azure Entra ID** | Microsoft | Company / SSO | No |
| **Okta** | Enterprise SaaS | Large orgs | No |

Your backend template works with **any OIDC IdP** via JWKS — change `.env` URLs only.

### 9.3 Backend token verification modes

| Mode | Env | Production? |
|------|-----|-------------|
| **JWKS** | `JWT_PROVIDER=jwks` | **Yes — use this** |
| **Static public key** | `JWT_PROVIDER=public_key` | Sometimes |
| **Shared secret** | `JWT_PROVIDER=shared_secret` | **Dev only** |

### 9.4 Decision guide

```mermaid
flowchart TD
    Start[Need auth for real users?] -->|No| Dev[Option A: local JWT]
    Start -->|Yes| Q1{Public internet app?}
    Q1 -->|Yes| PKCE[Authorization Code + PKCE + JWKS]
    Q1 -->|Internal / capstone| Learn[Keycloak + password grant + JWKS]
```

---

## 10. How the backend verifies tokens (JWKS)

### Local (Option A)

```
Token signed with JWT_SECRET (HS256)
Backend verifies with same JWT_SECRET
```

### Production (Option B)

```
Token signed with IdP private key (RS256)
Backend fetches public keys from JWKS URL
Backend verifies signature locally (keys cached)
```

**Backend does NOT call IdP on every request** for full token introspection (template default). It verifies locally using cached JWKS keys. See [README.md](../README.md#jwt-verification-at-scale).

### Required backend `.env` (production)

```env
JWT_PROVIDER=jwks
JWT_ALGORITHMS=RS256

JWT_ISSUER=http://localhost:8080/realms/capstone
JWT_JWKS_URL=http://localhost:8080/realms/capstone/protocol/openid-connect/certs
JWT_AUDIENCE=

JWT_REQUIRE_EXP=true
JWT_VERIFY_NBF=true
JWT_VERIFY_IAT=false
```

| Variable | Purpose |
|----------|---------|
| `JWT_ISSUER` | Must match token `iss` claim exactly |
| `JWT_JWKS_URL` | Public keys endpoint |
| `JWT_AUDIENCE` | Optional first test; set to client ID when stable |

**Critical:** Fully **restart** backend after `.env` change. Uvicorn `--reload` does not reload `.env`.

JWT verifier is cached at startup in `src/configs/_auth.py` (`get_jwt_verifier()`).

---

## 11. Permissions in the JWT

After authentication (401), authorization middleware checks **permissions** (403).

### How routes map to permissions

| Route | Required permission |
|-------|---------------------|
| `POST /api/v1/documents/upload` | `documents:create.one` |
| `GET /api/v1/documents/` | `documents:read.all` |
| `GET /api/v1/documents/{id}` | `documents:read.one` |

See [README.md](../README.md#authorization-plug-and-play).

### Example token payload (what IdP should provide)

```json
{
  "sub": "demo@capstone.local",
  "email": "demo@capstone.local",
  "iss": "http://localhost:8080/realms/capstone",
  "exp": 1735689600,
  "permissions": ["*:*.*"]
}
```

Or scoped:

```json
"permissions": ["documents:create.one", "documents:read.all"]
```

### Keycloak: add permissions claim

Keycloak does **not** add `permissions` by default. You must add a **mapper**:

1. **Clients** → `capstone-frontend` → **Client scopes** → `capstone-frontend-dedicated` → **Mappers**
2. **Add mapper** → **Hardcoded claim**
3. Token Claim Name: `permissions`
4. Claim value: `["*:*.*"]`
5. Claim JSON Type: **JSON**
6. Add to access token: **On**

Without this: login succeeds, upload returns **403 Insufficient permissions**.

---

## 12. Frontend role (Streamlit)

Location: `capstone/frontend/` (sibling of `backend/`).

| File | Role |
|------|------|
| `app.py` | Login screen + RAG UI |
| `auth.py` | `login_with_keycloak()`, `create_dev_token()` |
| `api_client.py` | Sends `Authorization: Bearer` to backend |

### Two sign-in modes in UI

| Tab | Mode | Needs |
|-----|------|-------|
| **Developer (local JWT)** | Option A | `JWT_SECRET` in frontend `.env` |
| **Production (Keycloak)** | Option B | `KEYCLOAK_ISSUER`, `KEYCLOAK_CLIENT_ID` |

### Frontend `.env` (production)

```env
API_BASE_URL=http://127.0.0.1:8000
AUTH_MODE=production

KEYCLOAK_ISSUER=http://localhost:8080/realms/capstone
KEYCLOAK_CLIENT_ID=capstone-frontend
KEYCLOAK_CLIENT_SECRET=
```

Token URL is built as: `{KEYCLOAK_ISSUER}/protocol/openid-connect/token`

---

## 13. Configuration reference

### Backend CORS (include Streamlit)

```env
CORS_ALLOW_ORIGINS=http://localhost,http://127.0.0.1,http://localhost:8501
```

### Side-by-side env comparison

| Variable | Option A (local) | Option B (production) |
|----------|------------------|------------------------|
| `JWT_PROVIDER` | `shared_secret` | `jwks` |
| `JWT_ALGORITHMS` | `HS256` | `RS256` |
| `JWT_SECRET` | `dev-secret-change-me` | empty |
| `JWT_ISSUER` | empty | `http://localhost:8080/realms/capstone` |
| `JWT_JWKS_URL` | empty | `.../protocol/openid-connect/certs` |
| Frontend auth | `JWT_SECRET` / Dev tab | `KEYCLOAK_*` / Production tab |

---

## 14. Hands-on setup with Keycloak

Follow these steps yourself (learning path).

### 14.1 Prerequisites

- Docker Desktop running
- Backend on `:8000`
- Frontend on `:8501`

### 14.2 Start Keycloak (Docker)

**Option 1 — Docker Compose** (if you created `docker-compose.keycloak.yml` at capstone root):

```powershell
cd "c:\my projects\capstone"
docker compose -f docker-compose.keycloak.yml up -d
```

**Option 2 — Single Docker command:**

```powershell
docker run -d --name capstone-keycloak -p 8080:8080 `
  -e KEYCLOAK_ADMIN=admin -e KEYCLOAK_ADMIN_PASSWORD=admin `
  quay.io/keycloak/keycloak:26.0.7 start-dev
```

Wait 30–60 seconds. Open http://localhost:8080 — admin console: `admin` / `admin`.

### 14.3 Create realm

1. Admin console → create realm **`capstone`**

### 14.4 Create user (no app signup needed)

1. **Users** → **Add user** — username: `demo`, email: `demo@capstone.local`
2. **Credentials** → set password `demo`, **Temporary: Off**

### 14.5 Create OAuth client

1. **Clients** → **Create client**
2. Client ID: **`capstone-frontend`**
3. Public client: **On**
4. **Direct access grants**: **On** (required for Streamlit password login)
5. Valid redirect URIs: `http://localhost:8501/*`
6. Web origins: `http://localhost:8501`

### 14.6 Add permissions mapper

See [Section 11](#11-permissions-in-the-jwt).

### 14.7 Update `.env` files

Backend and frontend — see [Section 10](#10-how-the-backend-verifies-tokens-jwks) and [Section 12](#12-frontend-role-streamlit).

Restart **both** backend and Streamlit.

### 14.8 Test with curl (before UI)

Get token:

```powershell
curl -X POST "http://localhost:8080/realms/capstone/protocol/openid-connect/token" `
  -H "Content-Type: application/x-www-form-urlencoded" `
  -d "grant_type=password" `
  -d "client_id=capstone-frontend" `
  -d "username=demo" `
  -d "password=demo"
```

Test API:

```powershell
curl -H "Authorization: Bearer YOUR_ACCESS_TOKEN" http://127.0.0.1:8000/api/v1/documents/
```

### 14.9 Test in Streamlit

1. http://localhost:8501
2. **Production (Keycloak)**
3. Login: `demo` / `demo`
4. Upload a document

---

## 15. Testing checklist

```
[ ] Docker running
[ ] Keycloak reachable at http://localhost:8080
[ ] Realm `capstone` exists
[ ] User `demo` with password (not temporary)
[ ] Client `capstone-frontend` with Direct access grants enabled
[ ] Permissions mapper on client (`permissions: ["*:*.*"]`)
[ ] backend/.env → JWT_PROVIDER=jwks, JWT_ISSUER, JWT_JWKS_URL
[ ] frontend/.env → KEYCLOAK_ISSUER, KEYCLOAK_CLIENT_ID
[ ] CORS includes http://localhost:8501
[ ] Backend fully restarted
[ ] Streamlit restarted
[ ] curl token request returns access_token
[ ] curl API with token returns 200 (not 401/403)
[ ] Streamlit Production login works
[ ] Document upload succeeds
```

---

## 16. Switching between Option A and Option B

### To production (Option B)

1. Start Keycloak.
2. Update backend + frontend `.env` (JWKS / KEYCLOAK_*).
3. Restart backend and Streamlit.
4. Use **Production (Keycloak)** tab.

### Back to local dev (Option A)

**Backend:**

```env
JWT_PROVIDER=shared_secret
JWT_ALGORITHMS=HS256
JWT_SECRET=dev-secret-change-me
JWT_ISSUER=
JWT_JWKS_URL=
JWT_AUDIENCE=
```

**Frontend:**

```env
AUTH_MODE=dev
JWT_SECRET=dev-secret-change-me
```

Restart both. Use **Developer (local JWT)** tab. See [local-auth.md](./local-auth.md).

You can stop Keycloak: `docker stop capstone-keycloak`

---

## 17. Troubleshooting FAQ

### `KEYCLOAK_ISSUER / KEYCLOAK_TOKEN_URL is not configured`

**Cause:** Frontend `.env` missing Keycloak vars.  
**Fix:** Set `KEYCLOAK_ISSUER` and `KEYCLOAK_CLIENT_ID`, restart Streamlit.

### `401 Authentication required`

**Cause:** No token sent.  
**Fix:** Sign in first; check `authenticated` state in Streamlit.

### `401 Invalid or expired token`

**Cause:** Backend still on `shared_secret` / wrong issuer / stale config / expired token.  
**Fix:** Match `JWT_ISSUER` to Keycloak realm URL; full backend restart; mint fresh token.

### `403 Insufficient permissions`

**Cause:** Token valid but missing `permissions` claim.  
**Fix:** Add Keycloak hardcoded mapper for `permissions`.

### Login works but upload fails

**Cause:** Often permissions or CORS.  
**Fix:** Mapper + `CORS_ALLOW_ORIGINS` includes `:8501`.

### Where is Developer (local JWT) tab?

Top of login page — radio/tabs: **Developer (local JWT)** vs **Production (Keycloak)**. Use Dev when Keycloak not configured.

### Do I need signup?

**No** for testing — create users in Keycloak admin.

### Does server restart invalidate token?

**No** for JWT — tokens are stateless. Expiry or secret/issuer change invalidates them.

### Is Keycloak always a separate physical server?

**No** — Docker on same laptop is fine. In cloud, use Auth0 instead.

---

## 18. How to explain this to a PM or teammate

**Non-technical:**

> “Users log in through a dedicated identity system like Keycloak. Our document AI API only checks they’re allowed in — it doesn’t store passwords.”

**Technical:**

> “The Streamlit client gets an OIDC access token from Keycloak. Our FastAPI resource server validates it via JWKS and enforces permissions from JWT claims. We don’t embed auth in the RAG API.”

**DevOps request:**

> “I need an OIDC IdP (Keycloak for capstone) with realm `capstone`, client `capstone-frontend`, direct access grants, and a JWT mapper for `permissions`. Backend uses `JWT_PROVIDER=jwks`.”

---

## 19. Code references in this repo

| Topic | File |
|-------|------|
| JWT verification (JWKS / shared secret) | `src/configs/_auth.py` |
| Authentication middleware | `src/middlewares/_authn.py` |
| Authorization / permissions | `src/middlewares/_authz.py` |
| Public routes (no auth) | `src/middlewares/_public_paths.py` |
| Swagger Bearer setup | `src/app.py` |
| README authorization | [README.md](../README.md) |
| Local dev auth | [local-auth.md](./local-auth.md) |
| Frontend login | `frontend/app.py`, `frontend/auth.py` |
| Test token pattern | `tests/conftest.py` |

---

## Related documents

| Document | Contents |
|----------|----------|
| [local-auth.md](./local-auth.md) | Option A — shared secret, minting tokens, Swagger |
| [production-auth-setup.md](./production-auth-setup.md) | Short setup checklist (points here for details) |
| [project-structure.md](./project-structure.md) | Controllers, services, where code lives |

---

## Summary

| Question | Answer |
|----------|--------|
| What is Option B? | IdP issues JWT; API verifies via JWKS |
| Separate FastAPI auth app? | **No** — external IdP |
| Always run Keycloak yourself? | **No** — can use Auth0/Azure cloud |
| Login page needed? | **Yes** for users — frontend or IdP UI |
| Signup in app? | **No** — users in Keycloak admin (for now) |
| Paste token in production? | **Dev only** — real users use login |
| Best capstone next step? | Keycloak Docker + admin setup + JWKS `.env` |
