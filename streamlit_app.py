"""UI chat utama (Streamlit).  Jalankan: uv run streamlit run streamlit_app.py"""
import asyncio
import json

import streamlit as st

import mcp_chat
from kebun import config

st.set_page_config(page_title="Asisten Kebun Pintar", page_icon="🌱")
st.title("🌱 Asisten Kebun Pintar")
st.caption("RAG (panduan tanaman) + MCP (sensor & jadwal penyiraman dari PostgreSQL)")


@st.cache_resource(show_spinner="Memuat model embedding & mengindeks dokumen...")
def get_store():
    from kebun.rag import DocStore

    store = DocStore()
    store.index()
    return store


with st.sidebar:
    endpoint = st.text_input("Endpoint MCP", value=config.MCP_ENDPOINT)
    st.subheader("Contoh pertanyaan")
    examples = [
        "Apakah cabai saya perlu disiram sekarang?",
        "Rangkum data sensor tomat 12 jam terakhir.",
        "Suhu ideal untuk selada berapa?",
        "Bagaimana kondisi sensor kangkung?",
        "Bagaimana cara merawat tanaman mawar?",
        "Siapa presiden pertama Indonesia?",
    ]
    for ex in examples:
        if st.button(ex, use_container_width=True):
            st.session_state["pending"] = ex
    if st.button("Hapus percakapan"):
        st.session_state.pop("messages", None)
        st.rerun()


def render_trace(trace):
    if not trace:
        return
    with st.expander(f"Bukti sumber ({len(trace)} pemanggilan tool)"):
        for t in trace:
            kind = "📄 RAG" if t["tool"] == "search_docs" else "📡 MCP"
            st.markdown(f"**{kind} · `{t['tool']}`** `{json.dumps(t['args'], ensure_ascii=False)}`")
            try:
                st.json(json.loads(t["result"]))
            except json.JSONDecodeError:
                st.code(t["result"])


st.session_state.setdefault("messages", [])
for m in st.session_state["messages"]:
    with st.chat_message(m["role"]):
        st.markdown(m["content"])
        render_trace(m.get("trace"))

prompt = st.chat_input("Tanya soal tanaman atau kondisi kebun...")
prompt = prompt or st.session_state.pop("pending", None)

if prompt:
    st.session_state["messages"].append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)
    with st.chat_message("assistant"):
        with st.spinner("Memeriksa data dan dokumen..."):
            history = [{"role": m["role"], "content": m["content"]}
                       for m in st.session_state["messages"][:-1]][-6:]
            try:
                result = asyncio.run(mcp_chat.ask(prompt, history, get_store(), endpoint))
            except Exception as e:
                result = {"answer": f"Terjadi kesalahan: {e}. Periksa API key, endpoint MCP, "
                                    "dan koneksi PostgreSQL.", "trace": []}
        st.markdown(result["answer"])
        render_trace(result["trace"])
    st.session_state["messages"].append(
        {"role": "assistant", "content": result["answer"], "trace": result["trace"]}
    )
