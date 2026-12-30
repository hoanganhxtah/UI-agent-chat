"""Super_RAGentic — Streamlit Chat UI."""

import html
import re
import time
import httpx
import streamlit as st
from components.sidebar import render_sidebar
from components.chat import render_messages
from services.api_client import get_documents, post_agent, stream_agent, upload_document

st.set_page_config(
    page_title="Super_RAGentic",
    page_icon="🧠",
    layout="wide",
)

# ── Sidebar ──────────────────────────────────────────────────────────────────
thread_id, show_steps, use_stream = render_sidebar()
session = st.session_state.sessions[thread_id]

# Strip [STATUS: ...] markers — chỉ dùng ở UI display, không cần ở backend
_STATUS_RE = re.compile(r"\[STATUS:\s*\w+\]", re.IGNORECASE)


def _strip_status(text: str) -> str:
    return _STATUS_RE.sub("", text).strip()


# ── Helpers ───────────────────────────────────────────────────────────────────
def _auto_name(text: str) -> str:
    short = text.strip().replace("\n", " ")[:25]
    return short + "…" if len(text.strip()) > 25 else short


_STEP_ICONS = {"tool_call": "🔧", "observation": "📄", "reason": "💡"}

_AGENT_BADGE = {
    "rag_agent": "📚 rag",
    "web_agent": "🌐 web",
    "supervisor": "🧭 supervisor",
}


def _render_step_event(step: dict):
    """Render một step event từ streaming hoặc từ history."""
    status  = step.get("status") or step.get("type", "")
    agent   = step.get("agent", "")
    tool    = step.get("tool", "")
    content = step.get("content", "")

    badge = _AGENT_BADGE.get(agent, f"`{agent}`") if agent else ""
    if status == "tool_start":
        st.markdown(f"🔧 **tool call** {badge} → `{tool}`")
        if content and content != "{}":
            st.code(content, language="json")
    elif status == "tool_end":
        st.markdown(f"📄 **tool result** {badge} ← `{tool}`")
        if content:
            st.code(content[:600] + ("…" if len(content) > 600 else ""), language=None)
    else:
        icon = _STEP_ICONS.get(status, "▸")
        st.markdown(f"{icon} **{status}** {badge}")
        if content:
            st.code(content, language=None)


def _render_thinking(text: str, expanded: bool = False):
    """Render reasoning dạng collapsible mờ."""
    if not text or not text.strip():
        return
    with st.expander("💭 Thinking", expanded=expanded):
        st.markdown(
            f"<div style='opacity:0.55; font-size:0.9em; white-space:pre-wrap'>{html.escape(text)}</div>",
            unsafe_allow_html=True,
        )


_DEFAULT_UPLOAD_TYPES = [
    "pdf", "docx", "pptx", "xlsx", "html", "htm", "md", "txt", "rst", "asciidoc", "adoc"
]
_MAX_UPLOAD_BYTES = 20 * 1024 * 1024


def _api_error_detail(exc: Exception) -> str:
    if isinstance(exc, httpx.HTTPStatusError):
        try:
            detail = exc.response.json().get("detail")
            if detail:
                return str(detail)
        except ValueError:
            pass
        return f"HTTP {exc.response.status_code}: {exc.response.text}"
    return str(exc)


def _render_knowledge_base():
    col_title, col_refresh = st.columns([5, 1])
    with col_title:
        st.subheader("📚 Kho dữ liệu RAG")
    with col_refresh:
        if st.button("🔄 Làm mới", use_container_width=True):
            st.rerun()

    for level, msg in st.session_state.pop("kb_flash", []):
        getattr(st, level)(msg)

    try:
        kb = get_documents()
    except Exception as exc:
        st.error(f"❌ Không kết nối được kho dữ liệu: {_api_error_detail(exc)}")
        return

    c1, c2, c3 = st.columns(3)
    c1.metric("Số bộ dữ liệu (Files)", kb.get("total_files", 0))
    c2.metric("Tổng số Chunks", kb.get("total_chunks", 0))
    c3.metric("Collection", kb.get("collection", "-"))
    st.caption(f"Embedding model: `{kb.get('embedding_model', '-')}`")

    st.divider()
    st.markdown("#### ⬆️ Upload tài liệu để Ingest thêm")
    exts = [e.lstrip(".") for e in kb.get("supported_extensions", [])] or _DEFAULT_UPLOAD_TYPES
    seq = st.session_state.get("kb_upload_seq", 0)
    files = st.file_uploader(
        "Chọn một hoặc nhiều file (tối đa 20MB/file — trùng tên sẽ cập nhật lại file cũ)",
        type=exts,
        accept_multiple_files=True,
        key=f"kb_uploader_{seq}",
    )

    if st.button("🚀 Bắt đầu Ingest", type="primary", disabled=not files):
        notices: list[tuple[str, str]] = []
        for f in files:
            if f.size > _MAX_UPLOAD_BYTES:
                notices.append(("error", f"❌ `{f.name}` vượt giới hạn 20MB."))
                continue
            with st.spinner(f"Đang ingest `{f.name}`…"):
                try:
                    res = upload_document(f.name, f.getvalue())
                    if res.get("status") == "success":
                        notices.append((
                            "success",
                            f"✅ `{f.name}` → đã nạp {res.get('chunks_added', 0)} chunk "
                            f"({res.get('took_ms', 0)} ms).",
                        ))
                    else:
                        notices.append((
                            "warning",
                            f"⚠️ `{f.name}` không trích xuất được nội dung text.",
                        ))
                except Exception as exc:
                    notices.append(("error", f"❌ `{f.name}` lỗi: {_api_error_detail(exc)}"))
        st.session_state.kb_flash = notices
        st.session_state.kb_upload_seq = seq + 1
        st.rerun()

    st.divider()
    st.markdown("#### 📄 Danh sách dữ liệu đã Ingest")
    docs = kb.get("documents", [])
    if not docs:
        st.info("Collection hiện đang rỗng. Hãy upload tài liệu ở trên để ingest.")
    else:
        rows = [
            {
                "Tên file": d.get("file_name", ""),
                "Định dạng": d.get("extension", ""),
                "Số chunk": d.get("chunk_count", 0),
                "Nguồn": d.get("source", ""),
            }
            for d in docs
        ]
        st.dataframe(rows, use_container_width=True, hide_index=True)


if st.session_state.get("active_view") == "📚 Kho dữ liệu":
    _render_knowledge_base()
    st.stop()


# ── Chat history ──────────────────────────────────────────────────────────────
render_messages(session["messages"])


# ── Chat input ────────────────────────────────────────────────────────────────
if prompt := st.chat_input("Nhập câu hỏi..."):

    # 1. Render user bubble
    session["messages"].append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    # 2. Auto-name on first message
    if len(session["messages"]) == 1:
        session["name"] = _auto_name(prompt)

    # 3. Assistant response
    with st.chat_message("assistant"):
        if use_stream:
            # ── STREAMING MODE ────────────────────────────────────────────
            accumulated_text     = ""
            collected_steps: list[dict] = []
            thinking_text        = ""   # reasoning tích lũy (1 chuỗi liên tục)
            time_response        = 0.0
            error_msg            = ""

            status_box           = st.status("⚡ Agent đang xử lý…", expanded=False)
            thinking_placeholder = st.empty()
            answer_placeholder   = st.empty()
            steps_placeholder    = st.empty()

            try:
                for event in stream_agent(prompt, thread_id, show_steps):
                    etype = event.get("type")

                    if etype == "thinking":
                        # Tích lũy reasoning vào 1 chuỗi, hiển thị collapsible mờ
                        thinking_text += event.get("content", "")
                        with thinking_placeholder.container():
                            _render_thinking(thinking_text, expanded=False)

                    elif etype == "token":
                        token = _strip_status(event.get("content", ""))
                        if token:
                            accumulated_text += token
                            answer_placeholder.markdown(accumulated_text + "▌")
                        # Đóng spinner khi token đầu tiên đến
                        status_box.update(state="complete", expanded=False)

                    elif etype == "step" and show_steps:
                        collected_steps.append(event)
                        with steps_placeholder.container():
                            with st.expander(
                                f"🔍 Reasoning ({len(collected_steps)} steps)",
                                expanded=False,
                            ):
                                for s in collected_steps:
                                    _render_step_event(s)

                    elif etype == "done":
                        time_response = event.get("time_response", 0.0)
                        # Dùng answer từ done event; fallback về accumulated
                        final = _strip_status(event.get("answer") or accumulated_text)
                        answer_placeholder.markdown(final)
                        accumulated_text = final
                        status_box.update(state="complete", expanded=False)

                    elif etype == "error":
                        error_msg = event.get("detail", "Unknown error")
                        status_box.update(label="❌ Lỗi", state="error")
                        break

            except Exception as e:
                error_msg = str(e)
                status_box.update(label="❌ Lỗi kết nối", state="error")

            # Render kết quả cuối
            if error_msg:
                answer_placeholder.error(f"❌ Lỗi: {error_msg}")
                session["messages"].append({
                    "role": "assistant",
                    "content": f"❌ Lỗi: {error_msg}",
                })
            else:
                if time_response:
                    st.caption(f"⏱️ {time_response}s · ⚡ streamed")
                session["messages"].append({
                    "role": "assistant",
                    "content": accumulated_text,
                    "steps": collected_steps,
                    "thinking": thinking_text,
                    "time": time_response,
                    "streamed": True,
                })

        else:
            # ── NORMAL MODE ──────────────────────────────────────────────
            with st.spinner("Agent đang suy nghĩ..."):
                try:
                    t0 = time.perf_counter()
                    data = post_agent(prompt, thread_id, show_steps)
                    time_resp = round(time.perf_counter() - t0, 2)
                    answer = _strip_status(data.get("answer", ""))
                    steps  = data.get("steps", [])

                    st.markdown(answer)

                    if steps:
                        with st.expander(f"Reasoning ({len(steps)} steps)"):
                            for s in steps:
                                icon = _STEP_ICONS.get(s.get("type", ""), "▸")
                                agent_tag = f" `{s['agent']}`" if s.get("agent") else ""
                                st.markdown(f"{icon} **{s['type']}**{agent_tag}")
                                st.code(s.get("content", ""), language=None)

                    if time_resp:
                        st.caption(f"⏱️ {time_resp}s")

                    session["messages"].append({
                        "role": "assistant",
                        "content": answer,
                        "steps": steps,
                        "time": time_resp,
                    })

                except Exception as e:
                    st.error(f"❌ Lỗi: {e}")
                    session["messages"].append({
                        "role": "assistant",
                        "content": f"❌ Lỗi: {e}",
                    })

