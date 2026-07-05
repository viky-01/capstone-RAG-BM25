import os
from pathlib import Path

import streamlit as st
from dotenv import load_dotenv

from api_client import ApiError, BackendClient
from auth import (
    AuthError,
    create_dev_token,
    keycloak_token_url,
    login_with_keycloak,
    token_user_label,
)

load_dotenv(Path(__file__).resolve().parent / ".env")

DEFAULT_API_URL = os.getenv("API_BASE_URL", "http://127.0.0.1:8000")
DEFAULT_AUTH_MODE = os.getenv("AUTH_MODE", "dev").strip().lower()
DEFAULT_JWT_SECRET = os.getenv("JWT_SECRET", "test-secret")
DEFAULT_JWT_ALGORITHM = os.getenv("JWT_ALGORITHM", "HS256")
KEYCLOAK_ISSUER = os.getenv("KEYCLOAK_ISSUER", "").strip()
KEYCLOAK_CLIENT_ID = os.getenv("KEYCLOAK_CLIENT_ID", "capstone-frontend").strip()
KEYCLOAK_CLIENT_SECRET = os.getenv("KEYCLOAK_CLIENT_SECRET", "").strip()
KEYCLOAK_TOKEN_URL = (
    os.getenv("KEYCLOAK_TOKEN_URL", "").strip()
    or (keycloak_token_url(KEYCLOAK_ISSUER) if KEYCLOAK_ISSUER else "")
)

st.set_page_config(
    page_title="Capstone RAG Platform",
    page_icon="📚",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    """
<style>
    .block-container { padding-top: 1.5rem; }
    div[data-testid="stMetric"] {
        background: linear-gradient(135deg, #1e293b 0%, #0f172a 100%);
        border: 1px solid #334155;
        border-radius: 12px;
        padding: 1rem;
    }
    .status-ready { color: #22c55e; font-weight: 600; }
    .status-processing { color: #f59e0b; font-weight: 600; }
    .status-failed { color: #ef4444; font-weight: 600; }
    .source-card {
        background: #0f172a;
        border-left: 4px solid #6366f1;
        padding: 0.75rem 1rem;
        border-radius: 8px;
        margin-bottom: 0.5rem;
    }
</style>
""",
    unsafe_allow_html=True,
)


def init_session():
    defaults = {
        "api_url": DEFAULT_API_URL,
        "auth_mode": DEFAULT_AUTH_MODE,
        "authenticated": False,
        "jwt_secret": DEFAULT_JWT_SECRET,
        "jwt_algorithm": DEFAULT_JWT_ALGORITHM,
        "jwt_token": "",
        "jwt_role": "admin",
        "user_label": "",
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


def logout():
    for key in (
        "authenticated",
        "jwt_token",
        "user_label",
        "refresh_token",
    ):
        if key in st.session_state:
            del st.session_state[key]
    st.session_state["authenticated"] = False
    st.session_state["jwt_token"] = ""
    st.rerun()


def set_session_token(token: str, *, mode: str, user_label: str | None = None):
    st.session_state["jwt_token"] = token
    st.session_state["authenticated"] = True
    st.session_state["auth_mode"] = mode
    st.session_state["user_label"] = user_label or token_user_label(token)
    st.rerun()


def render_login_page():
    st.markdown("## Sign in to Capstone RAG")

    keycloak_ready = bool(KEYCLOAK_TOKEN_URL and KEYCLOAK_CLIENT_ID)
    default_mode = "Developer (local JWT)" if not keycloak_ready else "Production (Keycloak)"

    if not keycloak_ready:
        st.success(
            "**Use local JWT for now** — Keycloak is not configured. "
            "Select **Developer (local JWT)** below and click **Generate dev token**."
        )

    login_mode = st.radio(
        "Sign-in method",
        options=["Developer (local JWT)", "Production (Keycloak)"],
        index=0 if default_mode == "Developer (local JWT)" else 1,
        horizontal=True,
        label_visibility="collapsed",
    )

    st.divider()

    if login_mode == "Production (Keycloak)":
        _render_production_login()
    else:
        _render_dev_login()


def _render_production_login():
    st.markdown("#### Identity provider login")
    st.caption(
        "Production login uses Keycloak. Requires KEYCLOAK_* vars in frontend/.env."
    )
    st.info(
        "**What happens here:** you enter real credentials → the frontend asks "
        "**Keycloak (IdP)** for an access token → that token is sent to the backend "
        "on every API call. You never mint or paste tokens manually in production."
    )

    if not KEYCLOAK_TOKEN_URL or not KEYCLOAK_CLIENT_ID:
        st.warning(
            "Configure `KEYCLOAK_ISSUER` and `KEYCLOAK_CLIENT_ID` in `frontend/.env` "
            "and set backend `JWT_PROVIDER=jwks`. See `docs/local-auth.md` in the backend."
        )

    with st.form("production_login", clear_on_submit=False):
        username = st.text_input("Email or username", key="prod_username")
        password = st.text_input("Password", type="password", key="prod_password")
        submitted = st.form_submit_button("Sign in", type="primary", use_container_width=True)

    if submitted:
        if not KEYCLOAK_TOKEN_URL:
            st.error("KEYCLOAK_ISSUER / KEYCLOAK_TOKEN_URL is not configured.")
        else:
            with st.spinner("Contacting identity server..."):
                try:
                    result = login_with_keycloak(
                        username,
                        password,
                        token_url=KEYCLOAK_TOKEN_URL,
                        client_id=KEYCLOAK_CLIENT_ID,
                        client_secret=KEYCLOAK_CLIENT_SECRET or None,
                    )
                    if result.get("refresh_token"):
                        st.session_state["refresh_token"] = result["refresh_token"]
                    set_session_token(
                        result["access_token"],
                        mode="production",
                    )
                except AuthError as exc:
                    st.error(str(exc))

    with st.expander("Keycloak setup checklist"):
        st.markdown(
            """
1. Run Keycloak (or use company IdP).
2. Create realm + client (`capstone-frontend`).
3. Enable **Direct access grants** on the client (for this login form).
4. Add user roles / mappers so JWT includes `permissions` (see backend README).
5. Backend `.env`: `JWT_PROVIDER=jwks`, `JWT_ISSUER`, `JWT_AUDIENCE`.
6. Frontend `.env`: `AUTH_MODE=production`, `KEYCLOAK_ISSUER`, `KEYCLOAK_CLIENT_ID`.
            """
        )


def _render_dev_login():
    st.markdown("#### Developer — local JWT")
    st.caption("No signup. Same as minting a token for Swagger. Match JWT_SECRET with backend .env.")
    st.info(
        "**What happens here:** the app signs a JWT with `JWT_SECRET` — same as "
        "Option 1 in backend docs. No IdP. Click **Generate dev token** to enter the app."
    )

    st.session_state["jwt_role"] = st.selectbox(
        "Dev role",
        options=["admin", "user"],
        index=0 if st.session_state.get("jwt_role") == "admin" else 1,
    )

    if st.button("Generate dev token", type="primary", use_container_width=True):
        token = create_dev_token(
            st.session_state["jwt_secret"],
            role=st.session_state["jwt_role"],
            algorithm=st.session_state["jwt_algorithm"],
        )
        set_session_token(token, mode="dev")

    pasted = st.text_area(
        "Or paste existing JWT",
        height=80,
        placeholder="eyJ...",
        key="dev_paste_token",
    )
    if st.button("Use pasted token", use_container_width=True):
        if pasted.strip():
            set_session_token(pasted.strip(), mode="dev")
        else:
            st.error("Paste a token first.")

    with st.expander("Dev JWT settings"):
        st.session_state["jwt_secret"] = st.text_input(
            "JWT secret",
            value=st.session_state["jwt_secret"],
            type="password",
            help="Must match backend JWT_SECRET",
        )
        st.session_state["jwt_algorithm"] = st.text_input(
            "Algorithm",
            value=st.session_state["jwt_algorithm"],
        )


def get_client() -> BackendClient | None:
    token = st.session_state.get("jwt_token", "").strip()
    if not token:
        return None
    return BackendClient(st.session_state["api_url"], token)


def status_badge(status: str) -> str:
    colors = {
        "ready": ("#166534", "#dcfce7"),
        "processing": ("#92400e", "#fef3c7"),
        "failed": ("#991b1b", "#fee2e2"),
    }
    fg, bg = colors.get(status, ("#334155", "#f1f5f9"))
    return (
        f'<span style="background:{bg};color:{fg};padding:0.2rem 0.6rem;'
        f'border-radius:999px;font-size:0.8rem;font-weight:600;">{status}</span>'
    )


def sidebar():
    with st.sidebar:
        st.title("Capstone RAG")
        st.caption("Document intelligence & retrieval")

        mode = st.session_state.get("auth_mode", "dev")
        user = st.session_state.get("user_label") or "User"
        st.success(f"Signed in as **{user}**")
        st.caption(f"Auth mode: **{mode}**")

        if st.button("Sign out", use_container_width=True):
            logout()

        st.divider()
        st.subheader("Connection")
        st.session_state["api_url"] = st.text_input(
            "API base URL",
            value=st.session_state["api_url"],
        )

        client = get_client()
        if client:
            try:
                health = client.health()
                st.success(f"Backend online — {health.get('response', 'OK')}")
            except Exception as exc:
                st.error(f"Backend unreachable: {exc}")


def page_dashboard():
    st.header("Dashboard")
    st.write("Overview of your RAG backend and document pipeline.")

    client = get_client()
    if not client:
        st.info("Sign in to connect to the API.")
        return

    try:
        health = client.health()
        docs = client.list_documents(page_size=100)
    except ApiError as exc:
        st.error(f"API error ({exc.status_code}): {exc.detail}")
        return
    except Exception as exc:
        st.error(f"Connection failed: {exc}")
        return

    rows = docs.get("data", [])
    ready = sum(1 for d in rows if d.get("status") == "ready")
    processing = sum(1 for d in rows if d.get("status") == "processing")
    failed = sum(1 for d in rows if d.get("status") == "failed")

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Backend", "Healthy" if health else "Down")
    c2.metric("Documents", len(rows))
    c3.metric("Ready", ready)
    c4.metric("Processing / Failed", f"{processing} / {failed}")

    st.subheader("Recent documents")
    if not rows:
        st.info("No documents yet. Upload one from the Documents page.")
        return

    for doc in rows[:8]:
        cols = st.columns([3, 1, 1, 1])
        cols[0].write(f"**{doc.get('title', 'Untitled')}**")
        cols[1].markdown(status_badge(doc.get("status", "unknown")), unsafe_allow_html=True)
        cols[2].caption(f"ID {doc.get('id')}")
        cols[3].caption(str(doc.get("created_at", ""))[:19])


def page_documents():
    st.header("Documents")
    st.write("Upload PDF, DOCX, or TXT files. The backend chunks and indexes them for search.")

    client = get_client()
    if not client:
        st.info("Sign in to connect to the API.")
        return

    st.subheader("Upload")
    uploaded = st.file_uploader(
        "Choose a file",
        type=["pdf", "docx", "txt"],
        help="Supported formats match the backend file parser.",
    )
    if uploaded and st.button("Upload & ingest", type="primary"):
        with st.spinner("Uploading..."):
            try:
                result = client.upload_document(
                    uploaded.name,
                    uploaded.getvalue(),
                    uploaded.type or "application/octet-stream",
                )
                st.success(result.get("message", "Upload started."))
                st.json(result)
            except ApiError as exc:
                st.error(f"Upload failed ({exc.status_code}): {exc.detail}")

    st.divider()
    st.subheader("Library")

    try:
        docs = client.list_documents(page_size=50)
    except ApiError as exc:
        st.error(f"Could not load documents ({exc.status_code}): {exc.detail}")
        return

    rows = docs.get("data", [])
    if not rows:
        st.info("No documents in the library.")
        return

    for doc in rows:
        with st.expander(f"{doc.get('title')} — ID {doc.get('id')}", expanded=False):
            c1, c2, c3 = st.columns(3)
            c1.markdown(
                f"Status: {status_badge(doc.get('status', 'unknown'))}",
                unsafe_allow_html=True,
            )
            c2.write(f"Created: {doc.get('created_at', '—')}")
            c3.write(f"Updated: {doc.get('updated_at', '—')}")

            if doc.get("failure_reason"):
                st.error(doc["failure_reason"])

            if doc.get("status") == "processing":
                if st.button("Refresh status", key=f"status_{doc['id']}"):
                    try:
                        status = client.get_document_status(doc["id"])
                        st.json(status)
                    except ApiError as exc:
                        st.error(exc.detail)

            if st.button("Delete document", key=f"del_{doc['id']}", type="secondary"):
                try:
                    client.delete_document(doc["id"])
                    st.success("Document deleted.")
                    st.rerun()
                except ApiError as exc:
                    st.error(f"Delete failed ({exc.status_code}): {exc.detail}")


def page_search():
    st.header("Search")
    st.write("Run lexical, dense, hybrid, or reranked retrieval over indexed chunks.")

    client = get_client()
    if not client:
        st.info("Sign in to connect to the API.")
        return

    query = st.text_input("Search query", placeholder="What are you looking for?")
    mode = st.selectbox(
        "Search mode",
        options=[
            ("bm25", "BM25 — keyword / lexical"),
            ("dense", "Dense — semantic embeddings"),
            ("hybrid", "Hybrid — BM25 + dense (RRF)"),
            ("reranked", "Reranked — hybrid + Cohere rerank"),
        ],
        format_func=lambda x: x[1],
    )
    top_k = st.slider("Top K results", 1, 20, 5)

    if st.button("Search", type="primary", disabled=not query.strip()):
        with st.spinner("Searching..."):
            try:
                results = client.search(mode[0], query.strip(), top_k=top_k)
            except ApiError as exc:
                st.error(f"Search failed ({exc.status_code}): {exc.detail}")
                return

        if not results:
            st.warning("No results returned.")
            return

        st.success(f"Found {len(results)} result(s)")
        st.dataframe(results, use_container_width=True, hide_index=True)


def page_ask():
    st.header("Ask AI")
    st.write(
        "Ask a natural-language question. The backend retrieves reranked context "
        "and generates an answer via the configured LLM."
    )

    client = get_client()
    if not client:
        st.info("Sign in to connect to the API.")
        return

    question = st.text_area(
        "Your question",
        placeholder="Summarize the key points from my uploaded documents...",
        height=100,
    )
    top_k = st.slider("Context chunks", 1, 10, 5)

    if st.button("Ask", type="primary", disabled=not question.strip()):
        with st.spinner("Thinking..."):
            try:
                result = client.ask(question.strip(), top_k=top_k)
            except ApiError as exc:
                st.error(f"Ask failed ({exc.status_code}): {exc.detail}")
                return

        st.subheader("Answer")
        st.markdown(result.get("answer", "_No answer returned._"))

        sources = result.get("sources", [])
        if sources:
            st.subheader("Sources")
            for src in sources:
                st.markdown(
                    f"""<div class="source-card">
                        Chunk <b>{src.get('chunk_id')}</b> · Doc <b>{src.get('document_id')}</b>
                        · Index <b>{src.get('chunk_index')}</b> · Score <b>{src.get('score', 0):.4f}</b>
                    </div>""",
                    unsafe_allow_html=True,
                )


def page_chunks():
    st.header("Chunks")
    st.write("Inspect how documents were split for retrieval.")

    client = get_client()
    if not client:
        st.info("Sign in to connect to the API.")
        return

    try:
        docs = client.list_documents(page_size=100)
    except ApiError as exc:
        st.error(f"Could not load documents ({exc.status_code}): {exc.detail}")
        return

    rows = [d for d in docs.get("data", []) if d.get("status") == "ready"]
    if not rows:
        st.info("No ready documents yet. Upload and wait for processing to finish.")
        return

    labels = {f"{d['title']} (ID {d['id']})": d["id"] for d in rows}
    selected = st.selectbox("Document", options=list(labels.keys()))
    doc_id = labels[selected]

    if st.button("Load chunks", type="primary"):
        with st.spinner("Loading chunks..."):
            try:
                chunks = client.get_document_chunks(doc_id)
            except ApiError as exc:
                st.error(f"Failed to load chunks ({exc.status_code}): {exc.detail}")
                return

        st.caption(f"{len(chunks)} chunk(s)")
        for chunk in chunks:
            with st.expander(f"Chunk {chunk.get('chunk_index')} — ID {chunk.get('id')}"):
                st.write(chunk.get("content", ""))


def page_audit_logs():
    st.header("Audit logs")
    st.write("Read-only trail of database changes captured by the backend.")

    client = get_client()
    if not client:
        st.info("Sign in to connect to the API.")
        return

    page = st.number_input("Page", min_value=1, value=1)
    page_size = st.selectbox("Page size", [10, 20, 50], index=1)

    if st.button("Load audit logs", type="primary"):
        with st.spinner("Loading..."):
            try:
                result = client.list_audit_logs(page=page, page_size=page_size)
            except ApiError as exc:
                st.error(f"Failed to load logs ({exc.status_code}): {exc.detail}")
                return

        pagination = result.get("pagination", {})
        st.caption(
            f"Page {pagination.get('current_page')} of {pagination.get('total_pages')} "
            f"({pagination.get('total_records')} records)"
        )

        rows = result.get("data", [])
        if not rows:
            st.info("No audit logs found.")
            return

        display_rows = []
        for row in rows:
            display_rows.append(
                {
                    "id": row.get("id"),
                    "table": row.get("table_name"),
                    "record_id": row.get("record_id"),
                    "action": row.get("action"),
                    "performed_by": row.get("performed_by"),
                    "performed_at": row.get("performed_at"),
                }
            )
        st.dataframe(display_rows, use_container_width=True, hide_index=True)

        selected_id = st.selectbox(
            "Inspect log entry",
            options=[r["id"] for r in rows],
            format_func=lambda i: f"Log #{i}",
        )
        detail = next(r for r in rows if r["id"] == selected_id)
        st.json({"old_value": detail.get("old_value"), "new_value": detail.get("new_value")})


def main():
    init_session()

    if not st.session_state.get("authenticated") or not st.session_state.get("jwt_token"):
        render_login_page()
        return

    sidebar()

    pages = {
        "Dashboard": page_dashboard,
        "Documents": page_documents,
        "Search": page_search,
        "Ask AI": page_ask,
        "Chunks": page_chunks,
        "Audit Logs": page_audit_logs,
    }

    choice = st.sidebar.radio("Navigate", list(pages.keys()))
    pages[choice]()


if __name__ == "__main__":
    main()
