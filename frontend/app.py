import os
from pathlib import Path

import streamlit as st
from dotenv import load_dotenv

from api_client import ApiError, BackendClient
from auth import create_dev_token

load_dotenv(Path(__file__).resolve().parent / ".env")

DEFAULT_API_URL = os.getenv("API_BASE_URL", "http://127.0.0.1:8000")
DEFAULT_JWT_SECRET = os.getenv("JWT_SECRET", "test-secret")
DEFAULT_JWT_ALGORITHM = os.getenv("JWT_ALGORITHM", "HS256")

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
        "jwt_secret": DEFAULT_JWT_SECRET,
        "jwt_algorithm": DEFAULT_JWT_ALGORITHM,
        "jwt_token": "",
        "jwt_role": "admin",
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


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

        st.divider()
        st.subheader("Connection")
        st.session_state["api_url"] = st.text_input(
            "API base URL",
            value=st.session_state["api_url"],
        )

        st.subheader("Authentication")
        st.session_state["jwt_role"] = st.selectbox(
            "Dev role",
            options=["admin", "user"],
            index=0 if st.session_state["jwt_role"] == "admin" else 1,
            help="Admin gets full CRUD; user is read-only.",
        )

        col1, col2 = st.columns(2)
        with col1:
            if st.button("Generate token", use_container_width=True):
                st.session_state["jwt_token"] = create_dev_token(
                    st.session_state["jwt_secret"],
                    role=st.session_state["jwt_role"],
                    algorithm=st.session_state["jwt_algorithm"],
                )
                st.rerun()
        with col2:
            if st.button("Clear token", use_container_width=True):
                st.session_state["jwt_token"] = ""
                st.rerun()

        st.session_state["jwt_token"] = st.text_area(
            "JWT token",
            value=st.session_state["jwt_token"],
            height=100,
            placeholder="Paste a JWT or click Generate token",
        )

        with st.expander("Advanced JWT settings"):
            st.session_state["jwt_secret"] = st.text_input(
                "JWT secret (dev)",
                value=st.session_state["jwt_secret"],
                type="password",
            )
            st.session_state["jwt_algorithm"] = st.text_input(
                "Algorithm",
                value=st.session_state["jwt_algorithm"],
            )

        client = get_client()
        if client:
            try:
                health = client.health()
                st.success(f"Backend online — {health.get('response', 'OK')}")
            except Exception as exc:
                st.error(f"Backend unreachable: {exc}")
        else:
            st.warning("Add a JWT token to use the API.")


def page_dashboard():
    st.header("Dashboard")
    st.write("Overview of your RAG backend and document pipeline.")

    client = get_client()
    if not client:
        st.info("Generate or paste a JWT in the sidebar to connect.")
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
        st.info("Generate or paste a JWT in the sidebar to connect.")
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
        st.info("Generate or paste a JWT in the sidebar to connect.")
        return

    query = st.text_input("Search query", placeholder="What are you looking for?")
    mode = st.selectbox(
        "Search mode",
        options=[
            ("bm25", "BM25 — keyword / lexical"),
            ("dense", "Dense — semantic embeddings"),
            ("hybrid", "Hybrid — BM25 + dense (RRF)"),
            ("reranked", "Reranked — hybrid + Cohere rerank"),
            ("compare", "Compare All — Show all 4 searches side-by-side"),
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

        if mode[0] == "compare":
            st.success("Comparison complete")
            c1, c2 = st.columns(2)
            with c1:
                st.markdown("**BM25**")
                st.dataframe(results.get("bm25", []), use_container_width=True, hide_index=True)
            with c2:
                st.markdown("**Dense**")
                st.dataframe(results.get("dense", []), use_container_width=True, hide_index=True)

            c3, c4 = st.columns(2)
            with c3:
                st.markdown("**Hybrid**")
                st.dataframe(results.get("hybrid", []), use_container_width=True, hide_index=True)
            with c4:
                st.markdown("**Reranked**")
                st.dataframe(results.get("reranked", []), use_container_width=True, hide_index=True)
        else:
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
        st.info("Generate or paste a JWT in the sidebar to connect.")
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
        st.info("Generate or paste a JWT in the sidebar to connect.")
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
        st.info("Generate or paste a JWT in the sidebar to connect.")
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
