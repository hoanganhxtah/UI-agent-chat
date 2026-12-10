"""Super_RAGentic — Streamlit Chat UI."""

import html
import re
import time
import streamlit as st
from components.sidebar import render_sidebar
from components.chat import render_messages
from services.api_client import post_agent, stream_agent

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

