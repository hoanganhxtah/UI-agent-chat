"""Chat component: renders message history and reasoning steps."""

import html
import streamlit as st

_STEP_ICONS = {
    "tool_call": "🔧",
    "observation": "📄",
    "reason": "💡",
}

_AGENT_BADGE = {
    "rag_agent": "📚 rag",
    "web_agent": "🌐 web",
    "supervisor": "🧭 supervisor",
}


def _render_step(step: dict):
    """Render một step — tương thích cả format non-stream và stream."""
    # Stream format dùng "status" (tool_start / tool_end)
    # Non-stream format dùng "type" (tool_call / observation / reason)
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
        agent_tag = f" {badge}" if badge else ""
        st.markdown(f"{icon} **{status}**{agent_tag}")
        if content:
            st.code(content, language=None)


def render_messages(messages: list):
    """Render all messages in the chat history."""
    for msg in messages:
        role = msg["role"]
        with st.chat_message(role):
            # Thinking blocks (assistant only) — hiển thị trước câu trả lời
            if role == "assistant" and msg.get("thinking"):
                thinking = msg["thinking"]
                # Tương thích cả format cũ (list) lẫn mới (string)
                if isinstance(thinking, list):
                    thinking = "\n\n".join(thinking)
                if thinking.strip():
                    with st.expander("💭 Thinking", expanded=False):
                        st.markdown(
                            f"<div style='opacity:0.55; font-size:0.9em; white-space:pre-wrap'>{html.escape(thinking)}</div>",
                            unsafe_allow_html=True,
                        )

            st.markdown(msg["content"])

            # Reasoning steps (assistant only)
            if role == "assistant" and msg.get("steps"):
                steps = msg["steps"]
                label = f"{'🔍' if msg.get('streamed') else '📋'} Reasoning ({len(steps)} steps)"
                with st.expander(label):
                    for step in steps:
                        _render_step(step)

            # Response time + mode badge
            if role == "assistant" and msg.get("time"):
                mode = "⚡ streamed" if msg.get("streamed") else ""
                suffix = f" · {mode}" if mode else ""
                st.caption(f"⏱️ {msg['time']}s{suffix}")
