"""Sidebar: session management + settings."""

import uuid
import streamlit as st
from services.api_client import check_health


def _init_state():
    """Ensure all session-state keys exist."""
    if "sessions" not in st.session_state:
        # sessions: {thread_id: {"name": str, "messages": list}}
        first_id = str(uuid.uuid4())[:8]
        st.session_state.sessions = {
            first_id: {"name": "Phiên mới", "messages": []}
        }
        st.session_state.active_thread = first_id

    if "show_steps" not in st.session_state:
        st.session_state.show_steps = False

    if "use_stream" not in st.session_state:
        st.session_state.use_stream = True

    if "active_view" not in st.session_state:
        st.session_state.active_view = "💬 Chat"


def render_sidebar():
    """Draw the sidebar and return (active_thread_id, show_steps, use_stream)."""
    _init_state()

    with st.sidebar:
        st.markdown("## 🧠 Super_RAGentic")
        st.caption("Multi-Agent RAG Assistant")

        st.radio(
            "Chế độ",
            ["💬 Chat", "📚 Kho dữ liệu"],
            horizontal=True,
            label_visibility="collapsed",
            key="active_view",
        )

        st.divider()

        # -- New session button --
        if st.button("＋ Phiên mới", use_container_width=True):
            new_id = str(uuid.uuid4())[:8]
            st.session_state.sessions[new_id] = {
                "name": "Phiên mới",
                "messages": [],
            }
            st.session_state.active_thread = new_id
            st.rerun()

        # -- Session list --
        for tid, info in reversed(list(st.session_state.sessions.items())):
            label = info["name"]
            n = len(info["messages"])
            is_active = tid == st.session_state.active_thread
            btn_type = "primary" if is_active else "secondary"

            if st.button(
                f"{'●' if is_active else '○'} {label} ({n})",
                key=f"sess_{tid}",
                use_container_width=True,
                type=btn_type,
            ):
                st.session_state.active_thread = tid
                st.rerun()

        st.divider()

        # -- Settings --
        st.session_state.show_steps = st.toggle(
            "📋 Hiển thị reasoning", value=st.session_state.show_steps
        )
        st.session_state.use_stream = st.toggle(
            "⚡ Streaming response", value=st.session_state.use_stream
        )

        # -- Backend status --
        healthy = check_health()
        status = "🟢 Connected" if healthy else "🔴 Disconnected"
        st.caption(f"Backend: {status}")

    return st.session_state.active_thread, st.session_state.show_steps, st.session_state.use_stream
