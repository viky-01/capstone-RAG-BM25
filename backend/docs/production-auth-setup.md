# Production Auth — Quick Setup Checklist

**Full guide (terminology, confusion, all options, FAQ):** [production-auth.md](./production-auth.md)

This page is a short checklist only. Read the main doc for **why** each step exists.

---

## URLs

| Service | URL |
|---------|-----|
| Keycloak admin | http://localhost:8080 |
| Frontend | http://localhost:8501 |
| Backend API | http://127.0.0.1:8000 |

Test user (after Keycloak setup): `demo` / `demo`

---

## Checklist

1. [ ] Start Keycloak (Docker) — see [production-auth.md §14](./production-auth.md#14-hands-on-setup-with-keycloak)
2. [ ] Create realm `capstone`, user `demo`, client `capstone-frontend`
3. [ ] Enable **Direct access grants** on client
4. [ ] Add **permissions** hardcoded claim mapper (`["*:*.*"]`)
5. [ ] Backend `.env` → `JWT_PROVIDER=jwks`, `JWT_ISSUER`, `JWT_JWKS_URL`
6. [ ] Frontend `.env` → `KEYCLOAK_ISSUER`, `KEYCLOAK_CLIENT_ID`
7. [ ] Restart backend + Streamlit
8. [ ] Test curl token → test API → test Streamlit **Production** login

---

## Switch back to local JWT

See [production-auth.md §16](./production-auth.md#16-switching-between-option-a-and-option-b) and [local-auth.md](./local-auth.md).
